"""
Tâches Celery — app boutique (ajouté le 2026-09-19, correctif : les emails de commande étaient
jusqu'ici envoyés de façon SYNCHRONE depuis apps.boutique.notifications, appelée directement
dans le corps de la requête HTTP (CommandeViewSet.passer/annuler/changer_statut/expedier) —
contrairement à toutes les autres apps du projet (accounts, cotisations, adhesions, evenements,
communaute, vote), qui envoient systématiquement leurs emails via une tâche Celery (`.delay()`),
jamais en ligne dans la vue. Cette incohérence n'avait pas d'impact tant que SMTP n'était pas
configuré (échec quasi instantané, `fail_silently=True` l'avalait) : une fois de vraies
identifiants SMTP renseignés (Brevo), une requête `passer()` s'est mise à bloquer plusieurs
dizaines de secondes — le bouton "Confirmer la commande" restait bloqué côté membre — le temps
que la tentative de connexion SMTP échoue (Railway bloque le SMTP sortant sur les plans
Free/Trial/Hobby, voir docs/RAILWAY.md et Hosting_Migration_Vorschlag.md : la connexion reste
en attente au lieu d'être immédiatement refusée). Ce fichier aligne boutique sur la convention
du reste du projet : la vue continue de créer la notification in-app immédiatement (DB seule,
rapide, voir apps.notifications.services.notifier) mais l'email part désormais en tâche de fond
— la requête HTTP ne dépend donc plus jamais de la disponibilité/latence du serveur SMTP.
"""

import logging

from celery import shared_task
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.cotisations.auftragsmails import anrede
from apps.cotisations.teilzahlungen import bezahlt as teil_bezahlt
from apps.notifications.anlaesse import mail_an
from apps.notifications.email_cid import envoyer_email_cid, mail_de_fr
from apps.notifications.services import email_module_actif

from .auftragsmails import sende_bestellbestaetigung, sende_rechnung
from .emails import gutschein_texte
from .models import BonAchat, Commande, StatutCommande

logger = logging.getLogger(__name__)


def _destinataire_email(commande: Commande) -> str | None:
    user = getattr(commande.membre, "user", None)
    return user.email if user and user.email else None


def _details(commande: Commande) -> tuple[list, list]:
    """Bestellnummer, Artikel und Gesamtbetrag für die E-Mail (DE, FR)."""
    de, fr = [], []
    for ligne in commande.lignes.all():
        v = ligne.variante
        merkmale = " / ".join(filter(None, [v.taille, v.couleur]))
        text = f"{ligne.quantite} × {v.produit.nom}" + (f" ({merkmale})" if merkmale else "")
        de.append(("Artikel", text))
        fr.append(("Article", text))
    betrag = f"{commande.montant_total:.2f}".replace(".", ",") + " €"
    return [*de, ("Betrag", betrag)], [*fr, ("Montant", betrag)]


def _adresse_livraison(commande: Commande) -> str:
    return (
        f"{commande.nom_destinataire}\n"
        f"{commande.adresse_livraison}\n"
        f"{commande.code_postal_livraison} {commande.ville_livraison}, {commande.pays_livraison}"
    )


@shared_task
def envoyer_email_commande_confirmee(commande_id) -> None:
    try:
        commande = (
            Commande.objects.select_related("membre__user")
            .prefetch_related("lignes__variante__produit")
            .get(id=commande_id)
        )
    except Commande.DoesNotExist:
        return
    email = _destinataire_email(commande)
    if not email or not email_module_actif("boutique"):
        return
    sende_bestellbestaetigung(commande, email)


@shared_task
def sende_zahlungsbeleg_commande(commande_id) -> None:
    """Zahlung bestätigt : E-Mail mit der Rechnung (PDF) im Anhang."""
    commande = (
        Commande.objects.select_related("membre__user")
        .prefetch_related("lignes__variante__produit")
        .filter(id=commande_id, date_paiement_confirme__isnull=False)
        .first()
    )
    email = _destinataire_email(commande) if commande else None
    if email and email_module_actif("boutique"):
        sende_rechnung(commande, email)


_STATUS_TEXTE = {
    StatutCommande.EN_PREPARATION: (
        (
            "wird vorbereitet",
            "wir packen gerade deine Bestellung. Du hörst von uns, sobald sie " "unterwegs ist.",
        ),
        ("en préparation", "nous préparons votre commande. Vous serez informé dès son envoi."),
    ),
    StatutCommande.LIVREE: (
        (
            "wurde zugestellt",
            "deine Bestellung wurde zugestellt. Viel Freude damit! Stimmt etwas "
            "nicht, melde dich beim Verein: {mail}.",
        ),
        (
            "livrée",
            "votre commande a été livrée. Nous espérons qu'elle vous plaira ! En cas de "
            "problème, contactez l'association : {mail}.",
        ),
    ),
    StatutCommande.REMBOURSEE: (
        (
            "wurde erstattet",
            "wir haben dir den Betrag deiner Bestellung erstattet. Fragen? Melde "
            "dich beim Verein: {mail}.",
        ),
        (
            "remboursée",
            "nous vous avons remboursé votre commande. Des questions ? Contactez "
            "l'association : {mail}.",
        ),
    ),
}


# Erstattungen gehen immer per E-Mail hinaus.
_STATUS_ANLASS = {
    StatutCommande.EN_PREPARATION: "bestellung_vorbereitung",
    StatutCommande.LIVREE: "bestellung_zugestellt",
}


@shared_task
def envoyer_email_commande_statut(commande_id, statut) -> None:
    """Statusmails ohne eigenen Weg (Ghazi, 30.12.2026) : in Vorbereitung, zugestellt, erstattet."""
    commande = (
        Commande.objects.select_related("membre__user")
        .prefetch_related("lignes__variante__produit")
        .filter(id=commande_id, statut=statut)
        .first()
    )
    email = _destinataire_email(commande) if commande else None
    if statut not in _STATUS_TEXTE or not email or not email_module_actif("boutique"):
        return
    anlass = _STATUS_ANLASS.get(statut)
    if anlass and not mail_an(anlass, commande.membre.user):
        return
    (titel_de, text_de), (titel_fr, text_fr) = _STATUS_TEXTE[statut]
    nr, kontakt = commande.numero_commande, settings.VEREIN_EMAIL
    mail_de_fr(
        email,
        (
            f"Bestellung {nr} {titel_de}",
            [anrede("de", commande.membre), text_de.format(mail=kontakt)],
        ),
        (
            f"Commande {nr} {titel_fr}",
            [anrede("fr", commande.membre), text_fr.format(mail=kontakt)],
        ),
        details=_details(commande),
        lien=f"/boutique?onglet=commandes&commande={commande.id}",
    )


def _storno_text(commande: Commande) -> tuple[list[str], list[str]]:
    """Was die Person jetzt wissen muss : nichts mehr überweisen oder Rückzahlung klären."""
    de, fr = ["deine Bestellung wurde storniert."], ["votre commande a été annulée."]
    if commande.date_paiement_confirme or teil_bezahlt("commande", commande.pk):
        de.append(
            "Du hast sie schon bezahlt. Wegen der Rückzahlung melde dich bitte beim Verein: "
            f"{settings.VEREIN_EMAIL}. Nenne dabei die Bestellnummer."
        )
        fr.append(
            "Vous l'avez déjà payée. Pour le remboursement, contactez l'association : "
            f"{settings.VEREIN_EMAIL}, en indiquant le numéro de commande."
        )
        return de, fr
    if commande.zahlung_bis and commande.zahlung_bis < timezone.now():
        de = ["deine Bestellung wurde storniert, weil die Zahlungsfrist abgelaufen ist."]
        fr = ["votre commande a été annulée, car le délai de paiement est dépassé."]
    de.append(
        "Bitte überweise nichts mehr. Hast du schon überwiesen, melde dich beim Verein: "
        f"{settings.VEREIN_EMAIL}."
    )
    fr.append(
        "Merci de ne plus rien virer. Si vous avez déjà effectué un virement, contactez "
        f"l'association : {settings.VEREIN_EMAIL}."
    )
    return de, fr


@shared_task
def envoyer_email_commande_annulee(commande_id) -> None:
    try:
        commande = (
            Commande.objects.select_related("membre__user")
            .prefetch_related("lignes__variante__produit")
            .get(id=commande_id)
        )
    except Commande.DoesNotExist:
        return
    email = _destinataire_email(commande)
    if not email or not email_module_actif("boutique"):
        return
    nr = commande.numero_commande
    de, fr = _storno_text(commande)
    mail_de_fr(
        email,
        (f"Bestellung {nr} storniert", [anrede("de", commande.membre), *de]),
        (f"Commande {nr} annulée", [anrede("fr", commande.membre), *fr]),
        details=_details(commande),
        lien=f"/boutique?onglet=commandes&commande={commande.id}",
    )


@shared_task
def envoyer_email_commande_expediee(commande_id) -> None:
    try:
        commande = (
            Commande.objects.select_related("membre__user")
            .prefetch_related("lignes__variante__produit")
            .get(id=commande_id)
        )
    except Commande.DoesNotExist:
        return
    email = _destinataire_email(commande)
    if (
        not email
        or not email_module_actif("boutique")
        or not mail_an("bestellung_versendet", commande.membre.user)
    ):
        return
    nr = commande.numero_commande
    de, fr = _details(commande)
    if commande.numero_suivi:
        sendung = commande.numero_suivi + (
            f" ({commande.transporteur})" if commande.transporteur else ""
        )
        de.append(("Sendungsnummer", sendung))
        fr.append(("Numéro de suivi", sendung))
    adresse = _adresse_livraison(commande).replace("\n", ", ")
    de.append(("Lieferung an", adresse))
    fr.append(("Livraison à", adresse))
    mail_de_fr(
        email,
        (f"Bestellung {nr} ist unterwegs", ["Deine Bestellung wurde verschickt."]),
        (f"Commande {nr} expédiée", ["Votre commande vient d'être expédiée."]),
        details=(de, fr),
        lien=f"/boutique?onglet=commandes&commande={commande.id}",
    )


@shared_task
def envoyer_email_bon_achat_code(bon_achat_id) -> None:
    """E-Mail mit dem Gutscheincode (siehe emails.py), sobald ein Gutschein aktiv wird."""
    try:
        bon = BonAchat.objects.select_related("achete_par__user").get(id=bon_achat_id)
    except BonAchat.DoesNotExist:
        return
    user = getattr(bon.achete_par, "user", None)
    email = user.email if user and user.email else None
    if not email or not email_module_actif("boutique"):
        return

    # try/except mit Protokoll : eine misslungene Mail darf den Gutschein nie blockieren, muss aber
    # in den Logs des Workers sichtbar sein (Vorfall vom 23.09.2026).
    try:
        sujet, textes = gutschein_texte(bon)
        envoyer_email_cid(sujet=sujet, destinataire=email, textes=textes, lien="/boutique")
    except Exception:
        logger.exception(
            "Échec d'envoi de l'email de bon d'achat (bon_id=%s, code=%s, destinataire=%s) — "
            "le bon reste ACTIF et utilisable, seul l'email a échoué.",
            bon_achat_id,
            bon.code,
            email,
        )


@shared_task
def verfallene_zahlungen_stornieren(jetzt=None) -> int:
    """Release 6 (2026-10-12): unbezahlte Reservierungs-Bestellungen nach Ablauf der Zahlungsfrist
    (`Commande.zahlung_bis`) automatisch stornieren — Bestand wird wieder frei, ein eingelöster
    Gutschein wird zurückgebucht (gleiche Schritte wie `CommandeViewSet.annuler`). Idempotent:
    nur Bestellungen, die unter Sperre noch `en_attente` sind. Gibt die Anzahl zurück."""
    from .notifications import notifier_commande_annulee
    from .views import _annuler_bons_generes, _restituer_bon_achat, _restituer_stock

    jetzt = jetzt or timezone.now()
    kandidaten = list(
        Commande.objects.filter(
            statut=StatutCommande.EN_ATTENTE, zahlung_bis__isnull=False, zahlung_bis__lt=jetzt
        ).values_list("id", flat=True)
    )
    anzahl = 0
    for commande_id in kandidaten:
        with transaction.atomic():
            commande = Commande.objects.select_for_update().get(pk=commande_id)
            if (
                commande.statut != StatutCommande.EN_ATTENTE
                or teil_bezahlt("commande", commande.pk)
                or commande.zahlung_bis is None
                or commande.zahlung_bis >= jetzt
            ):
                continue
            _annuler_bons_generes(commande)
            _restituer_stock(commande)
            _restituer_bon_achat(commande)
            commande.statut = StatutCommande.ANNULEE
            commande.save(update_fields=["statut", "updated_at"])
        try:
            notifier_commande_annulee(commande)
        except Exception:  # noqa: BLE001 — Benachrichtigung darf den Verfall nie blockieren
            logger.exception(
                "Benachrichtigung für verfallene Bestellung %s fehlgeschlagen", commande_id
            )
        anzahl += 1
    return anzahl


@shared_task
def panier_reservierungen_freigeben() -> int:
    """Räumt abgelaufene Warenkorb-Reservierungen auf (2026-10-20). Die Verfügbarkeit hängt
    nicht von dieser Aufgabe ab (abgelaufene Zeilen zählen schon vorher nicht mehr), sie hält
    nur die Tabelle klein. Gibt die Anzahl gelöschter Zeilen zurück."""
    from . import panier

    return panier.bereinige_abgelaufene()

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
from django.core.mail import EmailMultiAlternatives, send_mail
from django.db import transaction
from django.utils import timezone

from apps.notifications.services import email_module_actif

from .auftragsmails import sende_bestellbestaetigung, sende_rechnung
from .models import BonAchat, Commande, StatutCommande

logger = logging.getLogger(__name__)


def _destinataire_email(commande: Commande) -> str | None:
    user = getattr(commande.membre, "user", None)
    return user.email if user and user.email else None


def _detail_lignes(commande: Commande) -> str:
    """Détail des articles commandés (demande utilisateur du 2026-09-19 : "Füge zu den
    versendeten Mails mehr Details. z.B. Details zur Bestelleng...") — une ligne par article,
    même contenu que le récapitulatif du stepper frontend (CommandeConfirmationPage)."""
    lignes = [
        f"  - {ligne.variante.produit.nom}"
        + (
            f" ({' / '.join(filter(None, [ligne.variante.taille, ligne.variante.couleur]))})"
            if ligne.variante.taille or ligne.variante.couleur
            else ""
        )
        + f" × {ligne.quantite} — {ligne.sous_total} €"
        for ligne in commande.lignes.all()
    ]
    return "\n".join(lignes)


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
    send_mail(
        subject=f"Commande {commande.numero_commande} annulée",
        message=(
            f"Votre commande {commande.numero_commande} d'un montant de "
            f"{commande.montant_total} € a été annulée.\n\n"
            f"Articles :\n{_detail_lignes(commande)}\n\n"
            "Le stock correspondant a été restitué au catalogue."
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[email],
        fail_silently=True,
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
    if not email or not email_module_actif("boutique"):
        return
    if commande.numero_suivi:
        suivi = (
            f"Numéro de suivi : {commande.numero_suivi}"
            + (f" ({commande.transporteur})" if commande.transporteur else "")
            + "\n\n"
        )
    else:
        suivi = ""
    send_mail(
        subject=f"Commande {commande.numero_commande} expédiée",
        message=(
            f"Votre commande {commande.numero_commande} vient d'être expédiée.\n\n"
            f"{suivi}"
            f"Articles :\n{_detail_lignes(commande)}\n\n"
            f"Adresse de livraison :\n{_adresse_livraison(commande)}"
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[email],
        fail_silently=True,
    )


@shared_task
def envoyer_email_bon_achat_code(bon_achat_id) -> None:
    """Email de bon d'achat (demande utilisateur du 2026-09-23 : "Der Code soll in einer
    schönen Email... geschickt werden") — appelée par notifications.notifier_bon_achat_actif dès
    qu'un BonAchat passe à ACTIF. Seul email HTML du module (voir apps.boutique.emails pour le
    pourquoi) : envoyé via EmailMultiAlternatives (texte brut + alternative HTML), plutôt que
    send_mail (texte brut seul) utilisé par les autres tâches de ce fichier."""
    try:
        bon = BonAchat.objects.select_related("achete_par__user").get(id=bon_achat_id)
    except BonAchat.DoesNotExist:
        return
    user = getattr(bon.achete_par, "user", None)
    email = user.email if user and user.email else None
    if not email or not email_module_actif("boutique"):
        return

    # Import différé (évite tout risque de dépendance circulaire au chargement de l'app, même
    # convention que les imports locaux de apps.notifications.services dans les autres apps).
    from .emails import rendre_email_bon_achat

    # Contrairement aux autres tâches de ce fichier (`fail_silently=True` sur send_mail, jamais
    # journalisé nulle part — acceptable pour elles, best-effort déjà établi dans tout le
    # projet), CET envoi est entouré d'un try/except explicite avec `logger.exception` (bug réel
    # constaté en production le 2026-09-23 : email non reçu, ni en boîte de réception ni en
    # spam, aucune trace nulle part côté serveur pour diagnostiquer — `fail_silently=True`
    # avalait silencieusement un éventuel échec SMTP, ET une exception Python levée pendant la
    # construction du message n'était de toute façon PAS couverte par `fail_silently`, qui ne
    # s'applique qu'à `.send()`, et remontait comme un échec de tâche Celery invisible sans
    # consulter les logs du worker — c'est très exactement ce qui s'est produit : le logo était
    # alors joint en pièce jointe inline (Content-ID), une fonctionnalité que le backend Anymail/
    # Brevo utilisé en prod (voir EMAIL_BACKEND, config/settings/prod.py) ne supporte pas du tout
    # (`AnymailUnsupportedFeature: Brevo does not support inline attachments`, levée AVANT tout
    # envoi réseau) — ce traceback n'est apparu que grâce à ce try/except, remplacé depuis par le
    # logo hébergé en URL (voir apps.boutique.emails, aucune pièce jointe plus nécessaire).
    # Comportement de ce bloc inchangé (jamais de levée/retry, un email raté ne doit jamais faire
    # échouer la commande sous-jacente) mais désormais visible dans les logs de `celery_worker`.
    try:
        sujet, corps_texte, corps_html = rendre_email_bon_achat(bon)
        message = EmailMultiAlternatives(
            subject=sujet,
            body=corps_texte,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[email],
        )
        message.attach_alternative(corps_html, "text/html")
        message.send(fail_silently=False)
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

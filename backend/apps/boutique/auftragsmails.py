"""Bestellbestätigung und Rechnung per E-Mail, im selben Aufbau wie alle anderen Aufträge
(apps.cotisations.auftragsmails) : Artikel, Betrag, Kontodaten, Verwendungszweck = Bestellnummer."""

import logging

from django.utils import timezone

from apps.cotisations.auftragsmails import anrede, beleg_texte, zahlungszeilen
from apps.notifications.email_cid import Texte, envoyer_email_cid

logger = logging.getLogger(__name__)

_ARTIKEL = {"de": "Artikel", "fr": "Article", "ar": "المنتج"}
_LIEFERUNG = {"de": "Lieferung an", "fr": "Livraison à", "ar": "التوصيل إلى"}


def _link(commande) -> str:
    return f"/boutique?onglet=commandes&commande={commande.id}"


def _euro(betrag) -> str:
    return f"{betrag:.2f}".replace(".", ",") + " €"


def _artikel(commande) -> list[str]:
    zeilen = []
    for ligne in commande.lignes.all():
        v = ligne.variante
        merkmale = " / ".join(filter(None, [v.taille, v.couleur]))
        zeilen.append(
            f"{ligne.quantite} × {v.produit.nom}"
            + (f" ({merkmale})" if merkmale else "")
            + f": {_euro(ligne.sous_total)}"
        )
    return zeilen


def _rechnung(commande) -> list[tuple[str, bytes, str]]:
    from .pdf import generate_facture_pdf

    try:
        pdf = generate_facture_pdf(commande)
    except Exception:  # die Mail kommt trotzdem an, die Rechnung gibt es auch in der App
        logger.exception("Rechnung konnte nicht erzeugt werden: %s", commande.numero_commande)
        return []
    return [(f"Rechnung-{commande.numero_commande}.pdf", pdf, "application/pdf")]


def sende_bestellbestaetigung(commande, email: str) -> bool:
    bezahlt = commande.date_paiement_confirme is not None or commande.montant_du <= 0
    anhaenge = _rechnung(commande) if commande.date_paiement_confirme else []
    frist = timezone.localtime(commande.zahlung_bis) if commande.zahlung_bis else None
    inhalte = {
        "de": (
            "Danke für deine Bestellung",
            f"wir haben deine Bestellung {commande.numero_commande} erhalten.",
            (
                ["Deine Bestellung ist schon bezahlt."]
                + (["Die Rechnung findest du im Anhang."] if anhaenge else [])
                if bezahlt
                else [
                    "Bitte überweise den Betrag und gib den Verwendungszweck genau so an.",
                    "Sobald deine Zahlung eingegangen ist, bekommst du die Rechnung.",
                ]
            ),
            "Bestellung ansehen",
        ),
        "fr": (
            "Merci pour votre commande",
            f"nous avons bien reçu votre commande {commande.numero_commande}.",
            (
                ["Votre commande est déjà payée."]
                + (["Vous trouverez la facture en pièce jointe."] if anhaenge else [])
                if bezahlt
                else [
                    "Merci de virer le montant en indiquant exactement la référence.",
                    "Dès réception du paiement, vous recevrez la facture.",
                ]
            ),
            "Voir la commande",
        ),
        "ar": (
            "شكرا على طلبك",
            f"لقد استلمنا طلبك {commande.numero_commande}.",
            (
                ["تم دفع طلبك."] + (["تجد الفاتورة في المرفقات."] if anhaenge else [])
                if bezahlt
                else [
                    "نرجو تحويل المبلغ مع كتابة المرجع كما هو تماما.",
                    "بعد وصول الدفع ستتلقى الفاتورة.",
                ]
            ),
            "عرض الطلب",
        ),
    }
    texte = {}
    for sprache, (titel, erhalten, absaetze, cta) in inhalte.items():
        details = [(_ARTIKEL[sprache], a) for a in _artikel(commande)]
        if not bezahlt:
            details += zahlungszeilen(
                sprache,
                betrag=commande.montant_du,
                referenz=commande.numero_commande,
                frist=frist,
            )
        details.append(
            (
                _LIEFERUNG[sprache],
                f"{commande.nom_destinataire}, {commande.adresse_livraison}, "
                f"{commande.code_postal_livraison} {commande.ville_livraison}",
            )
        )
        texte[sprache] = Texte(
            titre=titel,
            paragraphes=[anrede(sprache, commande.membre), erhalten, *absaetze],
            details=details,
            cta=cta,
        )
    return bool(
        envoyer_email_cid(
            sujet=f"Bestellung {commande.numero_commande} erhalten",
            destinataire=email,
            textes=texte,
            lien=_link(commande),
            anhaenge=anhaenge,
            fail_silently=True,
        )
    )


def sende_rechnung(commande, email: str) -> bool:
    anhaenge = _rechnung(commande)
    texte = beleg_texte(
        commande.membre,
        wofuer=f"Shop {commande.numero_commande}",
        betrag=commande.montant_du,
        bezahlt_am=commande.date_paiement_confirme,
        belegnummer=commande.numero_commande,
        anhang=bool(anhaenge),
    )
    return bool(
        envoyer_email_cid(
            sujet=f"{texte['de'].titre}: Bestellung {commande.numero_commande}",
            destinataire=email,
            textes=texte,
            lien=_link(commande),
            anhaenge=anhaenge,
            fail_silently=True,
        )
    )

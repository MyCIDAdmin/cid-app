"""E-Mail mit dem Gutscheincode (Wunsch vom 23.09.2026) — im gemeinsamen CID-Layout, DE und FR.

Bis zum 29.12.2026 gab es dafür eine eigene Vorlage in nur einer Sprache. Bilder nie als
`data:`-URI oder Inline-Anhang (`cid:`) einbetten : Gmail bzw. Brevo lehnen beides ab.
"""

from django.utils import timezone

from apps.notifications.email_cid import Texte

from .models import BonAchat


def _euro(betrag) -> str:
    return f"{betrag:,.2f}".replace(",", " ").replace(".", ",") + " €"


def gutschein_texte(bon: BonAchat) -> tuple[str, dict[str, Texte]]:
    """(Betreff, Texte) der E-Mail zu einem aktivierten Gutschein."""
    de = [("Dein Code", bon.code), ("Betrag", _euro(bon.solde))]
    fr = [("Votre code", bon.code), ("Montant", _euro(bon.solde))]
    if bon.date_expiration:
        bis = timezone.localtime(bon.date_expiration)
        de.append(("Gültig bis", f"{bis:%d.%m.%Y}"))
        fr.append(("Valable jusqu'au", f"{bis:%d/%m/%Y}"))
    return f"Dein Gutschein {bon.code} ist bereit", {
        "de": Texte(
            titre="Dein Gutschein ist bereit",
            paragraphes=[
                "Vielen Dank für deinen Kauf. Gib den Code im Shop beim Schritt „Versand“ ein, "
                "dann wird der Betrag abgezogen. Er gilt für mehrere Einkäufe, solange noch "
                "Guthaben da ist.",
                "Bewahre den Code sicher auf: Wer ihn kennt, kann ihn einlösen.",
            ],
            details=de,
            cta="Zum Shop",
        ),
        "fr": Texte(
            titre="Votre bon d'achat est prêt",
            paragraphes=[
                "Merci pour votre achat. Saisissez le code dans la boutique à l'étape "
                "« Livraison » pour déduire le montant. Il reste valable pour plusieurs achats "
                "tant qu'il conserve du solde.",
                "Conservez ce code en lieu sûr : toute personne qui le connaît peut l'utiliser.",
            ],
            details=fr,
            cta="Découvrir la boutique",
        ),
    }

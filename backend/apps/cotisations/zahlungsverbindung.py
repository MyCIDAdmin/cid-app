"""Bank- und PayPal-Daten des Vereins (Wunsch Ghazi, 2026-12-28) : Prüfung und Zugriff.

Die in der App hinterlegten PayPal-Zugangsdaten haben Vorrang ; fehlen sie, gelten weiterhin die
Umgebungsvariablen PAYPAL_* des Servers."""

import re
from dataclasses import dataclass

from django.conf import settings
from rest_framework.permissions import SAFE_METHODS, BasePermission

from apps.accounts.models import ROLE_LEVELS, Role


@dataclass(frozen=True)
class PayPalZugang:
    modus: str
    client_id: str
    client_secret: str
    webhook_id: str
    quelle: str  # "app" | "server" | "fehlt"

    @property
    def vollstaendig(self) -> bool:
        return bool(self.client_id and self.client_secret)


def secret_lesbar(wert: str) -> bool:
    """Nach einem Wechsel des SECRET_FIELD_KEY liefert das Feld den Geheimtext statt des Secrets
    zurück ; Fernet-Texte beginnen immer mit „gAAAA“."""
    return bool(wert) and not wert.startswith("gAAAA")


def paypal_zugang() -> PayPalZugang:
    from .models import Zahlungsverbindung

    v = Zahlungsverbindung.objects.filter(pk=1).first()
    if v is not None and v.paypal_client_id and secret_lesbar(v.paypal_client_secret):
        return PayPalZugang(
            v.paypal_modus, v.paypal_client_id, v.paypal_client_secret, v.paypal_webhook_id, "app"
        )
    server = (settings.PAYPAL_CLIENT_ID, settings.PAYPAL_CLIENT_SECRET)
    return PayPalZugang(
        settings.PAYPAL_MODE,
        *server,
        settings.PAYPAL_WEBHOOK_ID,
        "server" if all(server) else "fehlt"
    )


def normalisiere_iban(wert: str) -> str:
    return re.sub(r"\s+", "", wert or "").upper()


def iban_gueltig(iban: str) -> bool:
    """Aufbau, Länge (DE = 22) und Prüfziffer (ISO 13616, Modulo 97)."""
    if not re.fullmatch(r"[A-Z]{2}[0-9]{2}[A-Z0-9]{11,30}", iban):
        return False
    if iban.startswith("DE") and not re.fullmatch(r"DE[0-9]{20}", iban):
        return False
    ziffern = "".join(str(int(z, 36)) for z in iban[4:] + iban[:4])
    return int(ziffern) % 97 == 1


def iban_gruppiert(iban: str) -> str:
    return " ".join(iban[i : i + 4] for i in range(0, len(iban), 4))


class ZahlungsverbindungPermission(BasePermission):
    """Lesen ab Finanzdirektor, Ändern nur App-Administrator. Bewusst feste Stufe statt
    Matrix-Seite : wer die IBAN ändern kann, kann Zahlungen umleiten."""

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        rolle = Role.DIR_FINANCIER if request.method in SAFE_METHODS else Role.SUPER_ADMIN
        return ROLE_LEVELS.get(user.role, 0) >= ROLE_LEVELS[rolle]

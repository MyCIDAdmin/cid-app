"""Zugang nur für Erwachsene (Ghazi, 30.12.2026) : Konten gibt es ab 18 Jahren.

* Registrierung (Mitglied und Fan) : Geburtsdatum und ausdrückliche Bestätigung sind Pflicht.
* Bestehende Konten : unter 18 gesperrt bis zum 18. Geburtstag (wird bei jeder Anfrage neu
  berechnet, niemand muss freischalten) ; ohne Geburtsdatum fragt die App einmal danach.
* Minderjährige werden nur über das Konto eines Elternteils Mitglied (Karte, aber kein Konto).

Das Datum steht in der Mitgliedsfiche ; Konten ohne Fiche (Fans, reine Verwaltung) haben es in
`User.geburtsdatum`. Es bleibt eine Selbstauskunft, Ausweise werden nicht gespeichert."""

from datetime import date

from django.conf import settings
from django.db.models import Q
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied

MINDESTALTER = 18
HOECHSTALTER = 120
OK, FEHLT, UNTER_18 = "ok", "fehlt", "unter_18"

#: Ohne Altersfreigabe erreichbar : eigenes Konto lesen, Datum angeben, abmelden, Löschung wünschen.
FREI = (
    "/api/v1/auth/me/",
    "/api/v1/auth/alter/",
    "/api/v1/auth/logout/",
    "/api/v1/datenschutz/mein/",
)


class Altersschranke(PermissionDenied):
    default_detail = "Diese App ist erst ab 18 Jahren zugänglich."
    default_code = "alter_unter_18"


class GeburtsdatumFehlt(PermissionDenied):
    default_detail = "Bitte gib zuerst dein Geburtsdatum an."
    default_code = "alter_fehlt"


def jahre(geboren: date, heute: date | None = None) -> int:
    heute = heute or timezone.localdate()
    return heute.year - geboren.year - ((heute.month, heute.day) < (geboren.month, geboren.day))


def frei_ab(geboren: date) -> date:
    try:
        return geboren.replace(year=geboren.year + MINDESTALTER)
    except ValueError:  # 29. Februar
        return date(geboren.year + MINDESTALTER, 3, 1)


def geburtsdatum(user) -> date | None:
    membre = getattr(user, "membre", None)
    return membre.date_naissance if membre is not None else user.geburtsdatum


def status(user) -> str:
    if not settings.ALTERSPRUEFUNG:
        return OK
    geboren = geburtsdatum(user)
    if geboren is None:
        return FEHLT
    return OK if jahre(geboren) >= MINDESTALTER else UNTER_18


def pruefe_zugang(user, pfad: str) -> None:
    if pfad in FREI:
        return
    stand = status(user)
    if stand == UNTER_18:
        raise Altersschranke()
    if stand == FEHLT:
        raise GeburtsdatumFehlt()


def plausibel(wert: date) -> date:
    if wert > timezone.localdate() or jahre(wert) > HOECHSTALTER:
        raise serializers.ValidationError("Bitte prüfe das Geburtsdatum.")
    return wert


def volljaehrig(wert: date) -> date:
    """Feldprüfung für alles, was ein Konto anlegt oder das eigene Datum ändert."""
    if jahre(plausibel(wert)) < MINDESTALTER:
        raise serializers.ValidationError(
            "Ein Konto gibt es erst ab 18 Jahren. Kinder und Jugendliche meldet ein Elternteil "
            "über das eigene Konto an."
        )
    return wert


def bestaetigt(wert: bool) -> bool:
    if not wert:
        raise serializers.ValidationError("Bitte bestätige, dass du mindestens 18 Jahre alt bist.")
    return wert


def gesperrte_konten():
    """Aktive Konten, die wegen des Alters gerade keinen Zugang haben."""
    from .models import User

    heute = timezone.localdate()
    try:
        grenze = heute.replace(year=heute.year - MINDESTALTER)
    except ValueError:
        grenze = date(heute.year - MINDESTALTER, 2, 28)
    return (
        User.objects.filter(is_active=True)
        .filter(
            Q(membre__date_naissance__gt=grenze) | Q(membre__isnull=True, geburtsdatum__gt=grenze)
        )
        .select_related("membre", "fan_profil")
        .order_by("email")
    )

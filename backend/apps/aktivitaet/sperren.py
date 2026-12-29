"""Verdächtige Handlungen sofort sperren (29.12.2026, Wunsch Ghazi).

Jeder Protokolleintrag läuft beim Speichern durch `pruefe_eintrag` (Signal). Überschreitet ein
Konto oder eine IP-Adresse eine Schwelle, wird sofort gesperrt und werden alle App-Admins
benachrichtigt (Glocke samt Push/Telegram und E-Mail). Die Schwellen liegen bewusst über denen der
bloßen Hinweise in `regeln.py`, damit normale Büroarbeit niemanden aussperrt.

* Konto : `is_active=False` (damit greifen JWT, WebSocket, Passkey und Passwort sofort nicht mehr),
  alle Sitzungen enden, bis ein App-Admin freigibt.
* IP-Adresse : 24 Stunden keine Anmeldung, Registrierung oder andere Eingabe ohne Konto. Lesen
  und schon angemeldete Personen sind nicht betroffen.
* App-Admins werden nie gesperrt, nur gemeldet ; ebenso IP-Adressen, die ein App-Admin nutzt oder
  über die sich gerade mehrere Mitglieder anmelden (WLAN im Vereinsheim, Mobilfunknetz).
"""

import logging
from datetime import timedelta

from django.core.cache import cache
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import AuditLogEntry, Role, User

from . import kategorien as kat
from . import regeln
from .models import Auffaelligkeit, Sperre

logger = logging.getLogger("apps.aktivitaet")

IP_SPERRE_STUNDEN = 24
GEMEINSAME_IP_AB = 5  # so viele verschiedene Konten in 24 h : IP gehört nicht einer Person

# Regel → (Aktionen, Schwelle, Minuten)
IP_REGELN = {
    "fehlversuche": (kat.LOGIN_FEHLER, 10, 15),
    "bots": (("bot_abgewehrt",), 8, 30),
    "registrierungen": (("register", "register_fan"), 10, 60),
}
KONTO_REGELN = {
    "loeschungen": (tuple(a for a in kat.AKTIONEN if a.endswith("_geloescht")), 20, 10),
    "exporte": (tuple(a for a in kat.AKTIONEN if a.endswith("_export")), 10, 60),
    "beitragsflut": (("communaute_erstellt",), 60, 10),
    "ausspaehen": (("fremdzugriff",), 1, 10),  # gezählt in `fremdzugriff_zaehlen`
}
FREMDZUGRIFF_N, FREMDZUGRIFF_SEKUNDEN = 30, 600


# --- Erkennen ---------------------------------------------------------------------------------


def pruefe_eintrag(eintrag: AuditLogEntry) -> None:
    for regel, (aktionen, n, minuten) in KONTO_REGELN.items():
        if eintrag.user_id and eintrag.action in aktionen:
            _pruefe(regel, aktionen, n, minuten, user=eintrag.user)
    for regel, (aktionen, n, minuten) in IP_REGELN.items():
        if eintrag.ip_address and eintrag.action in aktionen:
            _pruefe(regel, aktionen, n, minuten, ip=str(eintrag.ip_address))


def _pruefe(regel, aktionen, schwelle, minuten, *, user=None, ip=None) -> None:
    jetzt = timezone.now()
    ziel = {"user": user} if user is not None else {"ip_address": ip}
    letzte = Sperre.objects.filter(user=user, ip_address=ip).order_by("-erstellt_am").first()
    if letzte is not None and letzte.aktiv:
        return
    seit = jetzt - timedelta(minutes=minuten)
    if letzte is not None and letzte.aufgehoben_am:  # nach der Freigabe neu zählen
        seit = max(seit, letzte.aufgehoben_am)
    anzahl = AuditLogEntry.objects.filter(action__in=aktionen, created_at__gte=seit, **ziel).count()
    if anzahl < schwelle:
        return
    if not cache.add(f"sperre:{regel}:{user.pk if user else ip}", 1, 60):
        return  # gleichzeitige Anfragen : nur einmal sperren und melden
    if user is not None:
        sperre_konto(user, regel, anzahl=anzahl, minuten=minuten)
    else:
        sperre_ip(ip, regel, anzahl=anzahl, minuten=minuten)


def fremdzugriff_zaehlen(user, pfad: str, ip) -> None:
    """Viele verschiedene fremde oder unbekannte Datensätze in kurzer Zeit (403/404) : so sieht das
    Durchprobieren von Adressen aus. Die App selbst erzeugt das nicht."""
    if cache.get(f"fremd-aus:{user.pk}"):
        return
    neu = cache.add(f"fremd:{user.pk}:{pfad}", 1, FREMDZUGRIFF_SEKUNDEN)
    if not neu:
        return
    schluessel = f"fremd-n:{user.pk}"
    cache.add(schluessel, 0, FREMDZUGRIFF_SEKUNDEN)
    if cache.incr(schluessel) < FREMDZUGRIFF_N:
        return
    cache.set(f"fremd-aus:{user.pk}", 1, FREMDZUGRIFF_SEKUNDEN)
    from apps.accounts.services import log_audit_event

    log_audit_event("fremdzugriff", user=user, ip_address=ip, anzahl=FREMDZUGRIFF_N)


# --- Sperren ----------------------------------------------------------------------------------


def _nur_melden(user=None, ip=None) -> bool:
    if user is not None:
        return user.role == Role.SUPER_ADMIN or user.is_superuser
    if User.objects.filter(role=Role.SUPER_ADMIN, is_active=True, last_known_ip=ip).exists():
        return True
    konten = (
        AuditLogEntry.objects.filter(
            action__in=kat.LOGIN_ERFOLG,
            ip_address=ip,
            user__isnull=False,
            created_at__gte=timezone.now() - timedelta(hours=24),
        )
        .values("user")
        .distinct()
        .count()
    )
    return konten >= GEMEINSAME_IP_AB


def sperre_konto(user, regel: str, *, anzahl: int, minuten: int) -> Sperre | None:
    from .services import name_von

    details = {"n": anzahl, "minuten": minuten, "name": name_von(user), "grund": regel}
    if _nur_melden(user=user):
        _melden("verdacht_admin", f"{user.pk}:{regel}", user=user, details=details)
        return None
    with transaction.atomic():
        sperre = Sperre.objects.create(user=user, grund=regel, details=details)
        user.is_active = False
        user.save(update_fields=["is_active"])
        sitzungen_beenden(user)
    _protokoll("konto_gesperrt", sperre, user=user)
    _melden("konto_gesperrt", sperre.pk, user=user, details=details)
    _mail_an_person(user, gesperrt=True)
    return sperre


def sperre_ip(ip: str, regel: str, *, anzahl: int, minuten: int) -> Sperre | None:
    details = {"n": anzahl, "minuten": minuten, "ip": ip, "grund": regel}
    if _nur_melden(ip=ip):
        _melden("verdacht_ip", f"{ip}:{regel}", ip=ip, details=details)
        return None
    sperre = Sperre.objects.create(
        ip_address=ip,
        grund=regel,
        details=details,
        bis=timezone.now() + timedelta(hours=IP_SPERRE_STUNDEN),
    )
    _protokoll("ip_gesperrt", sperre, ip=ip)
    _melden("ip_gesperrt", sperre.pk, ip=ip, details=details)
    return sperre


def ip_gesperrt(ip) -> bool:
    return bool(ip) and Sperre.aktive().filter(ip_address=ip).exists()


def konto_gesperrt(user) -> bool:
    return not user.is_active and Sperre.aktive().filter(user=user).exists()


def aufheben(sperre: Sperre, *, durch) -> None:
    if not sperre.aktiv:
        return
    with transaction.atomic():
        sperre.aufgehoben_am = timezone.now()
        sperre.aufgehoben_von = durch
        sperre.save(update_fields=["aufgehoben_am", "aufgehoben_von"])
        if sperre.user is not None:
            sperre.user.is_active = True
            sperre.user.save(update_fields=["is_active"])
        Auffaelligkeit.objects.filter(
            regel__in=("konto_gesperrt", "ip_gesperrt"),
            schluessel=str(sperre.pk),
            status=Auffaelligkeit.Status.OFFEN,
        ).update(
            status=Auffaelligkeit.Status.ERLEDIGT, erledigt_von=durch, erledigt_am=timezone.now()
        )
    _protokoll("sperre_aufgehoben", sperre, user=durch)
    if sperre.user is not None:
        _mail_an_person(sperre.user, gesperrt=False)


def sitzungen_beenden(user) -> None:
    from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

    for token in OutstandingToken.objects.filter(user=user, expires_at__gt=timezone.now()):
        BlacklistedToken.objects.get_or_create(token=token)


# --- Melden -----------------------------------------------------------------------------------


def _protokoll(aktion, sperre, *, user=None, ip=None) -> None:
    from apps.accounts.services import log_audit_event

    log_audit_event(aktion, user=user, ip_address=ip, grund=sperre.grund, objekt_id=str(sperre.pk))


def _melden(regel, schluessel, *, user=None, ip=None, details) -> None:
    """Hinweis speichern und die App-Admins im Hintergrund, aber sofort benachrichtigen."""
    from .alarm import speichern
    from .tasks import sperre_melden

    if regel.startswith("verdacht"):
        schluessel = f"{schluessel}:{int(timezone.now().timestamp() // 3600)}"
    neu = speichern(
        [
            {
                "regel": regel,
                "schluessel": str(schluessel),
                "gewicht": regeln.REGELN[regel][0],
                "user": user,
                "ip": ip,
                "details": details,
            }
        ]
    )
    if neu:
        ids = [str(a.pk) for a in neu]
        transaction.on_commit(lambda: sperre_melden.delay(ids), robust=True)


def _mail_an_person(user, *, gesperrt: bool) -> None:
    from .tasks import sperre_mail_an_person

    pk = str(user.pk)
    transaction.on_commit(lambda: sperre_mail_an_person.delay(pk, gesperrt), robust=True)

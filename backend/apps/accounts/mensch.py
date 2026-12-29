"""Prüfung „Mensch oder Bot?“ bei der Registrierung (29.12.2026) — ohne Drittanbieter.

Drei unsichtbare Hürden, keine Bilderrätsel und keine Cookies :
  1. verstecktes Feld `website` : Menschen sehen es nicht, einfache Bots füllen es aus ;
  2. Mindestzeit zwischen dem Öffnen der Seite und dem Absenden ;
  3. Rechenaufgabe : der Browser sucht im Hintergrund eine Zahl n, für die
     SHA-256("<aufgabe>:<n>") mit `BITS` Nullbits beginnt. Für eine Person unmerklich, für
     massenhafte Anmeldungen teuer.
Die Aufgabe ist signiert und nur einmal verwendbar. Gezielte, von Hand gesteuerte Anmeldungen hält
das nicht auf ; dafür gibt es die Bestätigung per E-Mail und die Sperren (apps.aktivitaet.sperren).
"""

import hashlib
import secrets
import time

from django.conf import settings
from django.core import signing
from django.core.cache import cache
from rest_framework.exceptions import APIException

SALT = "cid.accounts.mensch"
BITS = 16
MIN_SEKUNDEN = 3
MAX_SEKUNDEN = 2 * 3600


class MenschPruefungFehler(APIException):
    status_code = 400
    default_code = "mensch_pruefung"
    default_detail = (
        "Die Sicherheitsprüfung hat nicht geklappt. Bitte lade die Seite neu und versuche es noch "
        "einmal. / Le contrôle de sécurité a échoué. Rechargez la page et réessayez."
    )


def neue_aufgabe() -> dict:
    aufgabe = signing.dumps({"n": secrets.token_hex(8), "t": int(time.time())}, salt=SALT)
    return {"aufgabe": aufgabe, "bits": BITS, "gueltig_sekunden": MAX_SEKUNDEN}


def _nullbits(daten: bytes) -> int:
    return len(daten) * 8 - int.from_bytes(daten, "big").bit_length()


def _grund(daten) -> str:
    """Leerer Text = bestanden, sonst der Grund (nur fürs Protokoll)."""
    if str(daten.get("website") or "").strip():
        return "verstecktes_feld"
    pruefung = daten.get("mensch")
    if not isinstance(pruefung, dict):
        return "fehlt"
    aufgabe, loesung = str(pruefung.get("aufgabe") or ""), str(pruefung.get("loesung") or "")
    try:
        inhalt = signing.loads(aufgabe, salt=SALT, max_age=MAX_SEKUNDEN)
    except signing.SignatureExpired:
        return "abgelaufen"
    except signing.BadSignature:
        return "ungueltig"
    if time.time() - inhalt["t"] < MIN_SEKUNDEN:
        return "zu_schnell"
    if not loesung.isdigit() or len(loesung) > 12:
        return "falsch"
    if _nullbits(hashlib.sha256(f"{aufgabe}:{loesung}".encode()).digest()) < BITS:
        return "falsch"
    if cache.get(f"mensch:{inhalt['n']}"):
        return "schon_benutzt"
    return ""


def pruefen(request) -> None:
    """Vor dem Anlegen eines Kontos aufrufen ; wirft einen 400er mit Code `mensch_pruefung`."""
    if not settings.MENSCH_PRUEFUNG:
        return
    grund = _grund(request.data)
    if not grund:
        return
    from apps.aktivitaet.middleware import client_ip

    from .services import log_audit_event

    log_audit_event(
        "bot_abgewehrt",
        ip_address=client_ip(request),
        user_agent=request.META.get("HTTP_USER_AGENT", ""),
        grund=grund,
    )
    raise MenschPruefungFehler()


def verbrauchen(request) -> None:
    """Nach dem Anlegen : dieselbe Aufgabe darf kein zweites Konto öffnen."""
    if not settings.MENSCH_PRUEFUNG:
        return
    inhalt = signing.loads(request.data["mensch"]["aufgabe"], salt=SALT)
    cache.set(f"mensch:{inhalt['n']}", 1, MAX_SEKUNDEN)

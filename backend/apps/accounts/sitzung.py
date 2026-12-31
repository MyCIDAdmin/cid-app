"""Refresh-Token als HttpOnly-Cookie (30.12.2026) : Skripte im Browser können es nicht lesen.

Das Frontend schickt den Kopf `X-Sitzung` : „dauer“ (angemeldet bleiben) oder „fenster“ (bis
der Browser schließt). Dann steht das Token nur im Cookie und nicht mehr in der Antwort.
Ohne den Kopf, oder wenn App und API nicht zur selben Website gehören (dort blockieren Browser
solche Cookies), bleibt es beim Token in der Antwort.

Schutz vor fremden Seiten : SameSite=Strict, und den eigenen Kopf verwehrt CORS fremden Seiten.
"""

import hashlib
from urllib.parse import urlsplit

from django.conf import settings
from django.core.cache import cache
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.tokens import RefreshToken

COOKIE = "cid_sitzung"
PFAD = "/api/v1/auth/"
# So lange (Sekunden) gilt ein eben verbrauchtes Token noch einmal, siehe merken().
NACHFRIST = 60
# Gemeinsame Adressen eines Anbieters : zwei Dienste darunter sind verschiedene Websites.
GETEILT = {"railway.app"}


def _website(host: str) -> str:
    return ".".join(host.lower().split(".")[-2:])


def per_cookie(request) -> bool:
    if request.headers.get("X-Sitzung") not in ("dauer", "fenster"):
        return False
    herkunft = urlsplit(request.headers.get("Origin", "")).hostname
    ziel = urlsplit(f"//{request.get_host()}").hostname
    if not herkunft or not ziel:
        return False
    return herkunft == ziel or (
        _website(herkunft) == _website(ziel) and _website(ziel) not in GETEILT
    )


def token(request) -> str | None:
    """Refresh-Token der Anfrage : das Cookie ist immer das neueste, sonst aus dem Text."""
    cookie = request.COOKIES.get(COOKIE) if per_cookie(request) else None
    return cookie or request.data.get("refresh")


def uebergeben(request, response):
    """Verschiebt `refresh` aus der Antwort ins Cookie, wenn das Frontend es so will."""
    if per_cookie(request) and response.data.get("refresh"):
        dauer = request.headers["X-Sitzung"] == "dauer"
        response.set_cookie(
            COOKIE,
            response.data.pop("refresh"),
            max_age=int(api_settings.REFRESH_TOKEN_LIFETIME.total_seconds()) if dauer else None,
            path=PFAD,
            secure=not settings.DEBUG,
            httponly=True,
            samesite="Strict",
        )
    return response


def _schluessel(alt: str) -> str:
    return "sitzung:" + hashlib.sha256(alt.encode()).hexdigest()


def merken(alt: str, daten: dict) -> None:
    """Merkt sich kurz, was aus einem verbrauchten Token wurde.

    Wechselt jemand die Seite, während die App die Sitzung erneuert, kommt die Antwort nie an : der
    Browser schickt dann noch einmal das alte Token und würde abgemeldet."""
    cache.set(_schluessel(alt), dict(daten), NACHFRIST)


def gerade_erneuert(alt: str) -> dict | None:
    """Das Ergebnis von eben. Ist auch das schon verbraucht (mehrere Tabs), das nächste ; nach
    einer Abmeldung gibt es keines mehr."""
    daten = cache.get(_schluessel(alt)) if alt else None
    if not daten:
        return None
    try:
        RefreshToken(daten["refresh"])
    except TokenError:
        return gerade_erneuert(daten["refresh"])
    return dict(daten)


def beenden(response):
    response.delete_cookie(COOKIE, path=PFAD, samesite="Strict")
    return response

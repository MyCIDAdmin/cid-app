"""Refresh-Token im HttpOnly-Cookie und private Bilder (30.12.2026)."""

import json

import pytest
from django.conf import settings
from rest_framework.test import APIClient

from apps.accounts.management.commands.setup_minio_buckets import politique_lecture_publique
from apps.accounts.models import AuditLogEntry, User
from apps.accounts.sitzung import COOKIE
from config.privatbild import PrivatBildStorage

pytestmark = pytest.mark.django_db
A = "/api/v1/auth/"
KOPF = {
    "HTTP_X_SITZUNG": "dauer",
    "HTTP_ORIGIN": "https://my-cid.de",
    "HTTP_HOST": "api.my-cid.de",
}


@pytest.fixture(autouse=True)
def _hosts(settings):
    settings.ALLOWED_HOSTS = ["*"]


@pytest.fixture
def daten(db):
    User.objects.create_user(email="m@example.com", password="Sehr-Lang-1234", is_active=True)
    return {"email": "m@example.com", "password": "Sehr-Lang-1234"}


def test_token_nur_im_cookie_und_rotation(daten):
    c = APIClient()
    r = c.post(A + "login/", daten, format="json", **KOPF)
    assert r.status_code == 200 and "refresh" not in r.json()
    keks = r.cookies[COOKIE]
    assert keks["httponly"] and keks["samesite"] == "Strict" and keks["path"] == A
    assert keks["max-age"]
    alt = keks.value
    r = c.post(A + "token/refresh/", {}, format="json", **KOPF)
    assert r.status_code == 200 and r.json()["access"] and "refresh" not in r.json()
    assert r.cookies[COOKIE].value != alt
    # Ohne den eigenen Kopf (fremde Seite) zählt das Cookie nicht.
    ohne = {k: v for k, v in KOPF.items() if k != "HTTP_X_SITZUNG"}
    assert c.post(A + "token/refresh/", {}, format="json", **ohne).status_code in (400, 401)


def test_fenster_ist_ein_sitzungs_cookie(daten):
    r = APIClient().post(
        A + "login/", daten, format="json", **{**KOPF, "HTTP_X_SITZUNG": "fenster"}
    )
    assert r.cookies[COOKIE]["max-age"] == ""


@pytest.mark.parametrize(
    "aenderung",
    [
        {"HTTP_ORIGIN": "https://a.up.railway.app", "HTTP_HOST": "b.up.railway.app"},
        {"HTTP_X_SITZUNG": ""},
    ],
)
def test_sonst_wie_bisher_im_text(daten, aenderung):
    r = APIClient().post(A + "login/", daten, format="json", **{**KOPF, **aenderung})
    assert r.json()["refresh"] and COOKIE not in r.cookies


def test_alte_sitzung_wechselt_beim_erneuern_ins_cookie(daten):
    c = APIClient()
    alt = c.post(A + "login/", daten, format="json").json()["refresh"]
    r = c.post(A + "token/refresh/", {"refresh": alt}, format="json", **KOPF)
    assert "refresh" not in r.json() and r.cookies[COOKIE].value


def test_seitenwechsel_beim_erneuern_meldet_nicht_ab(daten):
    """Die Antwort geht verloren : dasselbe alte Token gilt kurz weiter, mit demselben Ergebnis."""
    c = APIClient()
    alt = c.post(A + "login/", daten, format="json", **KOPF).cookies[COOKIE].value
    neu = c.post(A + "token/refresh/", {}, format="json", **KOPF).cookies[COOKIE].value
    c.cookies[COOKIE] = alt
    r = c.post(A + "token/refresh/", {}, format="json", **KOPF)
    assert r.status_code == 200 and r.cookies[COOKIE].value == neu
    # Auch wenn ein anderer Tab inzwischen noch einmal erneuert hat.
    neuer = c.post(A + "token/refresh/", {}, format="json", **KOPF).cookies[COOKIE].value
    c.cookies[COOKIE] = alt
    r = c.post(A + "token/refresh/", {}, format="json", **KOPF)
    assert r.cookies[COOKIE].value == neuer != neu
    # Nach der Abmeldung lässt sich die Sitzung so nicht wieder öffnen.
    c.post(A + "logout/", {}, format="json", **KOPF)
    c.cookies[COOKIE] = alt
    assert c.post(A + "token/refresh/", {}, format="json", **KOPF).status_code == 401


def test_abmelden_widerruft_das_cookie_auch_ohne_zugriffstoken(daten):
    c = APIClient()
    token = c.post(A + "login/", daten, format="json", **KOPF).cookies[COOKIE].value
    r = c.post(A + "logout/", {}, format="json", **KOPF)
    assert r.status_code == 205 and r.cookies[COOKIE].value == ""
    assert AuditLogEntry.objects.filter(action="logout", user__isnull=False).exists()
    r = APIClient().post(A + "token/refresh/", {"refresh": token}, format="json")
    assert r.status_code == 401


def test_private_ordner_sind_nicht_oeffentlich():
    regel = json.loads(politique_lecture_publique(settings.AWS_STORAGE_BUCKET_NAME))
    ordner = regel["Statement"][0]["Resource"]
    for privat in ("membres/", "albums/", "fil/"):
        assert not any(privat in o for o in ordner)
    assert not any(o.endswith(f"{settings.AWS_STORAGE_BUCKET_NAME}/*") for o in ordner)


def test_bildlink_ist_signiert_und_bleibt_gleich():
    s = PrivatBildStorage()
    link = s.url("albums/1/2/foto.jpg")
    assert "Signature=" in link and s.url("albums/1/2/foto.jpg") == link

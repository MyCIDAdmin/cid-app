"""Tests — sofortige Sperren bei verdächtigen Handlungen und Mensch-Prüfung (29.12.2026)."""

import hashlib
import time

import pytest
from django.core import signing
from rest_framework.test import APIClient

from apps.accounts import mensch
from apps.accounts.models import AuditLogEntry, Role, User
from apps.accounts.services import log_audit_event
from apps.aktivitaet import sperren
from apps.aktivitaet.models import Auffaelligkeit, Sperre
from apps.aktivitaet.tasks import sperre_mail_an_person, sperre_melden
from apps.notifications.models import Notification

pytestmark = pytest.mark.django_db
PW = "Str0ng-Passw0rd!"


def _user(email="a@example.de", role=Role.MEMBRE, **kw):
    kw.setdefault("email_verifie", True)
    kw.setdefault("is_active", True)
    return User.objects.create_user(email=email, password=PW, role=role, **kw)


def _loeschen(user, n):
    for _ in range(n):
        log_audit_event("evenements_geloescht", user=user, ip_address="10.0.0.9")


def test_massenhaftes_loeschen_sperrt_konto_bis_zur_freigabe():
    admin = _user("admin@example.de", Role.SUPER_ADMIN)
    user = _user(role=Role.BUREAU_ADMIN)
    _loeschen(user, 19)
    user.refresh_from_db()
    assert user.is_active
    _loeschen(user, 5)
    user.refresh_from_db()
    assert not user.is_active
    sperre = Sperre.objects.get()
    assert sperre.user == user and sperre.bis is None

    r = APIClient().post("/api/v1/auth/login/", {"email": user.email, "password": PW})
    assert r.status_code == 403 and r.json()["code"] == "konto_gesperrt"

    c = APIClient()
    c.force_authenticate(admin)
    assert [s["grund"] for s in c.get("/api/v1/aktivitaet/sperren/").json()] == ["loeschungen"]
    assert c.post(f"/api/v1/aktivitaet/sperren/{sperre.pk}/aufheben/").status_code == 204
    user.refresh_from_db()
    assert user.is_active
    assert Auffaelligkeit.objects.get(regel="konto_gesperrt").status == "erledigt"
    # Nach der Freigabe wird neu gezählt, nicht sofort wieder gesperrt.
    _loeschen(user, 5)
    user.refresh_from_db()
    assert user.is_active


def test_app_admin_wird_nur_gemeldet():
    admin = _user("admin@example.de", Role.SUPER_ADMIN)
    _loeschen(admin, 25)
    admin.refresh_from_db()
    assert admin.is_active and not Sperre.objects.exists()
    assert Auffaelligkeit.objects.filter(regel="verdacht_admin").count() == 1


def test_meldung_an_admins_und_person(mailoutbox):
    admin = _user("admin@example.de", Role.SUPER_ADMIN)
    user = _user()
    sperren.sperre_konto(user, "exporte", anzahl=10, minuten=60)
    a = Auffaelligkeit.objects.get()
    assert sperre_melden([str(a.pk)]) == 1
    assert Notification.objects.filter(destinataire=admin).count() == 1
    assert sperre_mail_an_person(str(user.pk), True)
    empfaenger = {m.to[0]: m for m in mailoutbox}
    assert "Konto gesperrt" in empfaenger[admin.email].body
    assert "Compte bloqué" in empfaenger[admin.email].body
    assert "vorsorglich gesperrt" in empfaenger[user.email].subject


def _fehlversuche(ip, n=10):
    for _ in range(n):
        log_audit_event("login_failed", ip_address=ip)


def test_ip_sperre_blockiert_anmeldung_aber_nicht_lesen():
    user = _user()
    _fehlversuche("203.0.113.7")
    c = APIClient(HTTP_X_FORWARDED_FOR="203.0.113.7")
    daten = {"email": user.email, "password": PW}
    r = c.post("/api/v1/auth/login/", daten)
    assert r.status_code == 403 and r.json()["code"] == "ip_gesperrt"
    # Ein fremder Authorization-Kopf umgeht die Sperre nicht.
    r = c.post("/api/v1/auth/login/", daten, HTTP_AUTHORIZATION="Bearer x")
    assert r.json()["code"] == "ip_gesperrt"
    assert c.get("/api/v1/auth/mensch/").status_code == 200
    andere = APIClient(HTTP_X_FORWARDED_FOR="203.0.113.8")
    assert andere.post("/api/v1/auth/login/", daten).status_code == 200


def test_ip_sperre_laeuft_ab():
    from datetime import timedelta

    from django.utils import timezone

    _fehlversuche("203.0.113.7")
    assert sperren.ip_gesperrt("203.0.113.7")
    Sperre.objects.update(bis=timezone.now() - timedelta(minutes=1))
    assert not sperren.ip_gesperrt("203.0.113.7")


def test_gemeinsame_ip_und_admin_ip_werden_nicht_gesperrt():
    for i in range(5):
        log_audit_event("login_success", user=_user(f"m{i}@example.de"), ip_address="203.0.113.7")
    _fehlversuche("203.0.113.7")
    assert not sperren.ip_gesperrt("203.0.113.7")
    _user("admin@example.de", Role.SUPER_ADMIN, last_known_ip="203.0.113.9")
    _fehlversuche("203.0.113.9")
    assert not sperren.ip_gesperrt("203.0.113.9")
    assert Auffaelligkeit.objects.filter(regel="verdacht_ip").count() == 2


def test_durchprobieren_fremder_datensaetze_sperrt():
    user = _user()
    for i in range(29):
        sperren.fremdzugriff_zaehlen(user, f"/api/v1/membres/{i}/", None)
        sperren.fremdzugriff_zaehlen(user, "/api/v1/membres/1/", None)  # derselbe zählt einmal
    user.refresh_from_db()
    assert user.is_active
    sperren.fremdzugriff_zaehlen(user, "/api/v1/membres/99/", None)
    user.refresh_from_db()
    assert not user.is_active


def test_unbestaetigte_email_wird_erklaert():
    _user(is_active=False, email_verifie=False)
    r = APIClient().post("/api/v1/auth/login/", {"email": "a@example.de", "password": PW})
    assert r.json()["code"] == "email_nicht_bestaetigt"


# --- Mensch-Prüfung ---------------------------------------------------------------------------


def _loesung(alter=10):
    aufgabe = signing.dumps({"n": "abc", "t": int(time.time()) - alter}, salt=mensch.SALT)
    n = 0
    while mensch._nullbits(hashlib.sha256(f"{aufgabe}:{n}".encode()).digest()) < mensch.BITS:
        n += 1
    return {"aufgabe": aufgabe, "loesung": str(n)}


def test_mensch_pruefung_gruende():
    gut = _loesung()
    assert mensch._grund({"mensch": gut}) == ""
    assert mensch._grund({"mensch": gut, "website": "http://spam"}) == "verstecktes_feld"
    assert mensch._grund({}) == "fehlt"
    assert mensch._grund({"mensch": {**gut, "loesung": "abc"}}) == "falsch"
    assert mensch._grund({"mensch": {**gut, "aufgabe": "x" + gut["aufgabe"]}}) == "ungueltig"
    assert mensch._grund({"mensch": _loesung(alter=0)}) == "zu_schnell"


def test_registrierung_verlangt_pruefung_und_verbraucht_sie(settings, monkeypatch):
    settings.MENSCH_PRUEFUNG = True
    monkeypatch.setattr(mensch, "BITS", 8)
    daten = {
        "email": "neu@example.de",
        "password": PW,
        "consentement_rgpd": True,
        "volljaehrig": True,
        "langue_preferee": "de",
        "prenom": "Neu",
        "nom": "Mensch",
        "date_naissance": "1990-01-01",
        "telephone": "+4930123",
        "adresse_de": "Weg 1",
        "ville_de": "Berlin",
    }
    c = APIClient()
    r = c.post("/api/v1/auth/register/", daten, format="json")
    assert r.json()["code"] == "mensch_pruefung"
    assert r.status_code == 400 and not User.objects.filter(email="neu@example.de").exists()
    assert AuditLogEntry.objects.filter(action="bot_abgewehrt").count() == 1
    daten["mensch"] = _loesung()
    assert c.post("/api/v1/auth/register/", daten, format="json").status_code == 201
    daten["email"] = "neu2@example.de"
    assert c.post("/api/v1/auth/register/", daten, format="json").status_code == 400

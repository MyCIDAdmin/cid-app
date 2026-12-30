"""Sicherheitspaket vom 30.12.2026 : IP-Adresse, Anmeldesperre, zweiter Faktor nach Rechten, /admin,
Datenschutz-Aufsicht, Live-Verbindung ohne Token in der Adresse, Schlüsselwechsel."""

import logging

import pytest
from asgiref.sync import async_to_sync
from channels.testing import WebsocketCommunicator
from cryptography.fernet import Fernet, MultiFernet
from django.contrib import admin
from django.core.management import CommandError, call_command
from django.db import connection
from django.test import Client, RequestFactory
from rest_framework.test import APIClient

from apps.accounts import services
from apps.accounts.models import AuditLogEntry, Role, User
from apps.accounts.netz import client_ip
from apps.accounts.ws_auth import JWTAuthMiddleware
from apps.aktivitaet.review import privilegierte_konten
from apps.rbac.models import RoleDefinition, RoleModulePermission, UserRoleAssignment

pytestmark = pytest.mark.django_db
LOGIN = "/api/v1/auth/login/"


def konto(email="p@example.com", role=Role.MEMBRE, **kw):
    kw.setdefault("is_active", True)
    return User.objects.create_user(email=email, password="Richtig-lang-2026", role=role, **kw)


def client(user):
    c = APIClient()
    c.force_authenticate(user)
    return c


@pytest.mark.parametrize(
    "kopf,remote,erwartet",
    [
        ("203.0.113.9, 10.0.0.1", "100.64.0.3", "203.0.113.9"),
        ("", "100.64.0.3", "100.64.0.3"),
        ("<script>", "100.64.0.3", "100.64.0.3"),
        ("2001:db8::1", "100.64.0.3", "2001:db8::1"),
        ("quatsch", "", None),
    ],
)
def test_client_ip(kopf, remote, erwartet):
    r = RequestFactory().get("/", HTTP_X_FORWARDED_FOR=kopf, REMOTE_ADDR=remote)
    assert client_ip(r) == erwartet


def test_sperre_trifft_nur_konto_und_adresse(settings, monkeypatch):
    """Hinter dem Vorschaltdienst haben alle dieselbe REMOTE_ADDR : zehn Fehlversuche einer Person
    dürfen niemand anderen aussperren."""
    settings.AXES_FAILURE_LIMIT = 3
    monkeypatch.setattr("rest_framework.throttling.ScopedRateThrottle.allow_request", lambda *a: 1)
    konto("opfer@example.com")
    konto("andere@example.com")

    def login(email, passwort, ip):
        return APIClient().post(
            LOGIN,
            {"email": email, "password": passwort},
            HTTP_X_FORWARDED_FOR=ip,
            REMOTE_ADDR="100.64.0.3",
        )

    for _ in range(3):
        login("opfer@example.com", "falsch-falsch", "203.0.113.9")
    assert login("opfer@example.com", "Richtig-lang-2026", "203.0.113.9").status_code != 200
    assert login("andere@example.com", "Richtig-lang-2026", "198.51.100.7").status_code == 200
    assert login("opfer@example.com", "Richtig-lang-2026", "198.51.100.8").status_code == 200


def test_zweiter_faktor_nach_rechten():
    assert services.requires_2fa(konto("rh@example.com", Role.RH), "203.0.113.9", None)
    mitglied = konto("m@example.com")
    assert not services.requires_2fa(mitglied, "203.0.113.9", None)
    rolle = RoleDefinition.objects.create(slug="kasse", nom="Kasse")
    UserRoleAssignment.objects.create(user=mitglied, role=rolle)
    assert not services.requires_2fa(mitglied, "203.0.113.9", None)  # Rolle ohne Verwaltungsrecht
    RoleModulePermission.objects.create(role=rolle, module="page_finances", niveau_acces="lecture")
    assert services.requires_2fa(mitglied, "203.0.113.9", None)


def test_rechtepruefung_enthaelt_personalabteilung():
    rh, m = konto("rh@example.com", Role.RH), konto("m@example.com")
    konten = set(privilegierte_konten())
    assert rh in konten and m not in konten


def test_admin_verlangt_zweiten_faktor():
    chef = konto("chef@example.com", Role.SUPER_ADMIN, is_staff=True, is_superuser=True)
    c = Client()
    c.force_login(chef, backend="apps.accounts.backends.EmailBackend")
    r = c.get("/admin/", follow=True)
    assert "otp_token" in r.content.decode()


def test_protokoll_in_admin_nicht_loeschbar():
    r = RequestFactory().get("/")
    r.user = konto("chef@example.com", Role.SUPER_ADMIN, is_staff=True, is_superuser=True)
    assert not admin.site._registry[AuditLogEntry].has_delete_permission(r)


def test_wichtige_ereignisse_auch_im_serverprotokoll(caplog):
    logger = logging.getLogger("apps.audit")
    logger.addHandler(caplog.handler)
    try:
        u = konto()
        services.log_audit_event("loeschung_beantragt", user=u, ip_address="203.0.113.9")
        services.log_audit_event("login_success", user=u, ip_address="203.0.113.9")
    finally:
        logger.removeHandler(caplog.handler)
    zeilen = [r.getMessage() for r in caplog.records if r.name == "apps.audit"]
    assert zeilen and all("203.0.113.9" not in z and u.email not in z for z in zeilen)
    assert not any("login_success" in z for z in zeilen)


def test_datenschutz_aufsicht_sieht_alles_und_aendert_nichts():
    dsb = konto("dsb@example.com")
    c = client(dsb)
    assert c.get("/api/v1/aktivitaet/journal/").status_code == 403
    rolle = RoleDefinition.objects.get(slug="datenschutzbeauftragter")
    UserRoleAssignment.objects.create(user=dsb, role=rolle)
    c = client(User.objects.get(pk=dsb.pk))
    for pfad in (
        "aktivitaet/uebersicht/",
        "aktivitaet/journal/",
        "aktivitaet/auffaelligkeiten/",
        "aktivitaet/sperren/",
        "aktivitaet/berichte/",
        "aktivitaet/review/",
        "auth/alter/gesperrt/",
        "datenschutz/vorgaenge/",
    ):
        assert c.get(f"/api/v1/{pfad}").status_code == 200, pfad
    assert c.post("/api/v1/aktivitaet/review/").status_code == 403
    assert c.put("/api/v1/aktivitaet/pflege/", {}).status_code == 403
    assert c.get("/api/v1/datenschutz/personen/?q=ab").status_code == 403
    assert c.post("/api/v1/datenschutz/anonymisieren/", {}).status_code == 403


def test_live_verbindung_ueber_unterprotokoll(monkeypatch):
    gesehen = {}

    async def innen(scope, receive, send):
        gesehen["user"] = scope["user"]
        await receive()
        await send({"type": "websocket.accept"})

    async def finde(token):
        return f"konto:{token}"

    monkeypatch.setattr("apps.accounts.ws_auth.get_user_from_token", finde)

    async def verbinde():
        k = WebsocketCommunicator(JWTAuthMiddleware(innen), "/ws/x/", subprotocols=["cid", "a.b.c"])
        return await k.connect()

    verbunden, protokoll = async_to_sync(verbinde)()
    assert verbunden and protokoll == "cid" and gesehen["user"] == "konto:a.b.c"


def test_schluesselwechsel(monkeypatch):
    from apps.membres.tests.factories import MembreFactory

    alt, neu = Fernet(Fernet.generate_key()), Fernet(Fernet.generate_key())
    feld = "encrypted_model_fields.fields.CRYPTER"
    befehl = "apps.accounts.management.commands.felder_neu_verschluesseln.CRYPTER"
    monkeypatch.setattr(feld, MultiFernet([alt]))
    m = MembreFactory(cin="12345678")
    monkeypatch.setattr(befehl, MultiFernet([neu]))
    with pytest.raises(CommandError):
        call_command("felder_neu_verschluesseln")
    monkeypatch.setattr(befehl, MultiFernet([neu, alt]))
    call_command("felder_neu_verschluesseln")
    with connection.cursor() as c:
        pk = m._meta.pk.get_db_prep_value(m.pk, connection)  # SQLite kennt keine UUID
        c.execute(f"SELECT cin FROM {m._meta.db_table} WHERE id = %s", [pk])
        assert neu.decrypt(c.fetchone()[0].encode()) == b"12345678"

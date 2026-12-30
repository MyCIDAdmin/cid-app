"""Zugang nur ab 18 Jahren (apps.accounts.alter)."""

from datetime import date, timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from apps.accounts import alter
from apps.accounts.models import Role, User
from apps.accounts.ws_auth import get_user_from_token
from apps.membres.tests.factories import MembreFactory

pytestmark = pytest.mark.django_db
ME = "/api/v1/auth/me/"
ALTER = "/api/v1/auth/alter/"
GESPERRT = "/api/v1/auth/alter/gesperrt/"
GESCHUETZT = "/api/v1/notifications/"


@pytest.fixture(autouse=True)
def _schranke_an(settings, _ohne_altersschranke):
    settings.ALTERSPRUEFUNG = True


def _vor(jahre, tage=0):
    heute = timezone.localdate()
    return alter.frei_ab(heute).replace(year=heute.year - jahre) + timedelta(days=tage)


def _client(email="a@example.de", geboren=None, role=Role.MEMBRE, membre=False):
    user = User.objects.create_user(email=email, password="Password123!", is_active=True, role=role)
    if membre:
        MembreFactory(user=user, email=email, date_naissance=geboren)
    elif geboren:
        user.geburtsdatum = geboren
        user.save()
    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {AccessToken.for_user(user)}")
    c.user = user
    return c


def test_jahre_und_schaltjahr():
    assert alter.jahre(date(2008, 12, 30), date(2026, 12, 30)) == 18
    assert alter.jahre(date(2008, 12, 31), date(2026, 12, 30)) == 17
    assert alter.frei_ab(date(2008, 2, 29)) == date(2026, 3, 1)


@pytest.mark.parametrize("membre", [True, False])
def test_genau_am_18_geburtstag_offen(membre):
    assert _client("a@example.de", _vor(18), membre=membre).get(GESCHUETZT).status_code == 200
    c = _client("b@example.de", _vor(18, tage=1), membre=membre)
    r = c.get(GESCHUETZT)
    assert r.status_code == 403 and r.data["code"] == "alter_unter_18"
    # Eigenes Konto und Löschantrag bleiben erreichbar.
    assert c.get(ME).data["alter_status"] == "unter_18"
    assert c.get(ALTER).data["frei_ab"] == timezone.localdate() + timedelta(days=1)
    assert c.get("/api/v1/datenschutz/mein/").status_code == 200


def test_fehlendes_datum_einmal_angeben():
    c = _client()
    assert c.get(GESCHUETZT).data["code"] == "alter_fehlt"
    zukunft = (timezone.localdate() + timedelta(days=1)).isoformat()
    for daten in ({"geburtsdatum": "1990-01-01"}, {"geburtsdatum": zukunft, "richtig": True}):
        assert c.post(ALTER, daten, format="json").status_code == 400
    r = c.post(ALTER, {"geburtsdatum": "1990-01-01", "richtig": True}, format="json")
    assert r.data["status"] == "ok"
    assert c.get(GESCHUETZT).status_code == 200


def test_minderjaehrig_angegeben_laesst_sich_nicht_selbst_aendern():
    c = _client()
    daten = {"geburtsdatum": _vor(15).isoformat(), "richtig": True}
    assert c.post(ALTER, daten, format="json").data["status"] == "unter_18"
    daten["geburtsdatum"] = "1990-01-01"
    assert c.post(ALTER, daten, format="json").status_code == 400
    assert c.get(GESCHUETZT).status_code == 403


@pytest.mark.parametrize("membre", [True, False])
def test_nur_app_admin_berichtigt(membre):
    kind = _client("kind@example.de", _vor(15), membre=membre)
    admin = _client("admin@example.de", _vor(40), role=Role.SUPER_ADMIN)
    buero = _client("buero@example.de", _vor(40), role=Role.BUREAU_ADMIN)
    assert buero.get(GESPERRT).status_code == 403
    assert [z["email"] for z in admin.get(GESPERRT).data] == ["kind@example.de"]
    url = f"{GESPERRT}{kind.user.pk}/"
    daten = {"geburtsdatum": "1991-02-03", "begruendung": "Tippfehler, Ausweis gesehen"}
    assert buero.post(url, daten).status_code == 403
    assert admin.post(url, {"geburtsdatum": "1991-02-03"}).status_code == 400
    assert admin.post(url, daten).data["status"] == "ok"
    assert kind.get(GESCHUETZT).status_code == 200
    assert admin.get(GESPERRT).data == []


def test_eigenes_datum_nicht_auf_unter_18():
    c = _client(geboren=_vor(30), membre=True)
    pfad = "/api/v1/membres/moi/"
    assert c.patch(pfad, {"date_naissance": _vor(15).isoformat()}).status_code == 400


def test_registrierung_unter_18_abgelehnt():
    basis = {
        "email": "neu@example.de",
        "password": "Sehr-Sicher-123!",
        "prenom": "Neu",
        "nom": "Person",
        "consentement_rgpd": True,
        "volljaehrig": True,
        "date_naissance": _vor(18, tage=1).isoformat(),
    }
    mitglied = {"telephone": "+491", "adresse_de": "Weg 1", "ville_de": "Berlin"}
    for pfad, mehr in (
        ("/api/v1/auth/register/", mitglied),
        ("/api/v1/regionen/fan/registrieren/", {}),
    ):
        c = APIClient()
        r = c.post(pfad, {**basis, **mehr}, format="json")
        assert r.status_code == 400 and "date_naissance" in r.data["details"], r.data
        ohne = {**basis, **mehr, "date_naissance": _vor(18).isoformat(), "volljaehrig": False}
        r = c.post(pfad, ohne, format="json")
        assert r.status_code == 400 and "volljaehrig" in r.data["details"], r.data
    assert not User.objects.exists()


def test_websocket_ohne_freigabe_abgewiesen():
    kind = User.objects.create_user(email="k@example.de", password="x", is_active=True)
    kind.geburtsdatum = _vor(12)
    kind.save()
    token = str(AccessToken.for_user(kind))
    assert get_user_from_token.func(token).is_anonymous

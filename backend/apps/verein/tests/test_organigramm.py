"""Tests — Organigramm : Rechte, Sichtbarkeit, Veröffentlichen, freie Stellen, Datenschutz."""

import io
from datetime import timedelta
from unittest.mock import patch

import pytest
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.membres.tests.factories import MembreFactory
from apps.notifications.models import Notification, TypeNotification
from apps.projets.models import HilfeAngebot, ProjetStelle
from apps.verein.models import OrgaKnoten, OrgaPerson, OrgaStand
from apps.verein.tasks import erinnere_amtszeiten_task, uebersetze_knoten_task

pytestmark = pytest.mark.django_db(transaction=False)
BASIS = "/api/v1/verein"


def _user(role=Role.MEMBRE, email="u@example.de", **membre):
    user = User.objects.create_user(email=email, password="Password123!", role=role, is_active=True)
    return user, MembreFactory(user=user, statut="actif", **membre)


def _client(user=None):
    client = APIClient()
    if user is not None:
        client.force_authenticate(user)
    return client


def _bild(farbe="red"):
    puffer = io.BytesIO()
    Image.new("RGB", (900, 600), farbe).save(puffer, "PNG")
    return SimpleUploadedFile("ich.png", puffer.getvalue(), content_type="image/png")


@pytest.fixture
def buero():
    return _client(_user(Role.BUREAU_ADMIN, "buero@example.de")[0])


@pytest.fixture
def amira():
    return _user(email="amira@example.de", prenom="Amira", nom="Test")


def _knoten(client, **daten):
    antwort = client.post(f"{BASIS}/knoten/", {"titel_de": "Vorstand", **daten}, format="json")
    assert antwort.status_code == 201, antwort.data
    return antwort.data


def _person(client, membre):
    return client.post(f"{BASIS}/personen/", {"membre": str(membre.pk)}, format="json").data


def _veroeffentliche(client):
    antwort = client.post(f"{BASIS}/staende/", {}, format="json")
    assert antwort.status_code == 201, antwort.data
    return antwort.data


def _sicht(client, **params):
    return client.get(f"{BASIS}/organigramm/", params).data["knoten"]


def test_nur_berechtigte_pflegen(buero, amira):
    mitglied = _client(amira[0])
    for pfad in ("knoten", "staende"):
        assert mitglied.get(f"{BASIS}/{pfad}/").status_code == 403
        assert _client().get(f"{BASIS}/{pfad}/").status_code == 401
    assert mitglied.post(f"{BASIS}/personen/", {"name": "X"}).status_code == 403
    assert mitglied.get(f"{BASIS}/organigramm/?entwurf=1").status_code == 403
    assert _client().get(f"{BASIS}/organigramm/?entwurf=1").status_code == 403
    assert buero.get(f"{BASIS}/organigramm/?entwurf=1").status_code == 200


def test_entwurf_wird_erst_mit_veroeffentlichen_sichtbar(buero):
    _knoten(buero)
    assert _sicht(_client()) == []
    assert buero.get(f"{BASIS}/knoten/").data["geaendert"] is True
    _veroeffentliche(buero)
    assert [k["titel_de"] for k in _sicht(_client())] == ["Vorstand"]
    assert buero.get(f"{BASIS}/knoten/").data["geaendert"] is False


def test_leeres_organigramm_wird_nicht_veroeffentlicht(buero):
    assert buero.post(f"{BASIS}/staende/", {}).status_code == 400


def test_name_oeffentlich_erst_nach_zustimmung(buero, amira, django_capture_on_commit_callbacks):
    user, membre = amira
    person = _person(buero, membre)
    _knoten(buero, titel_de="Vorsitz", person=person["id"], amtszeit_bis="2030-01-01")
    buero.post(f"{BASIS}/personen/{person['id']}/foto/", {"foto": _bild()})
    ich = _client(user)
    assert ich.get(f"{BASIS}/mein-eintrag/").data["eintrag"] is None  # Entwurf
    mail.outbox.clear()
    with django_capture_on_commit_callbacks(execute=True):
        _veroeffentliche(buero)
    assert Notification.objects.filter(
        destinataire=user, type_notification=TypeNotification.ORGANIGRAMM
    ).exists()
    assert "organigramme" in mail.outbox[0].subject

    offen = _sicht(_client())[0]
    assert offen["person"] is None and offen["besetzt"] and offen["amtszeit_bis"] is None
    intern = _sicht(ich)[0]["person"]
    assert intern["name"] == "Amira Test" and intern["foto"] is None

    eintrag = ich.get(f"{BASIS}/mein-eintrag/").data["eintrag"]
    assert eintrag["aemter"][0]["titel_de"] == "Vorsitz"
    ich.patch(
        f"{BASIS}/mein-eintrag/", {"sichtbarkeit": "oeffentlich", "mit_bild": True}, format="json"
    )
    frei = _sicht(_client())[0]["person"]
    assert frei["name"] == "Amira Test" and frei["foto"] and frei["kontakt"] is None

    ich.patch(f"{BASIS}/mein-eintrag/", {"sichtbarkeit": "intern"}, format="json")
    assert _sicht(_client())[0]["person"] is None
    assert _sicht(buero)[0]["person"]["kontakt"] == str(membre.pk)
    assert _sicht(buero, ansicht="oeffentlich")[0]["person"] is None
    ich.patch(f"{BASIS}/mein-eintrag/", {"sichtbarkeit": "keine"}, format="json")
    assert _sicht(buero)[0]["person"] is None


def test_neues_bild_vom_buero_braucht_neue_zustimmung(buero, amira):
    user, membre = amira
    person = _person(buero, membre)
    _knoten(buero, person=person["id"])
    _veroeffentliche(buero)
    ich = _client(user)
    ich.post(f"{BASIS}/mein-eintrag/", {"foto": _bild()})
    ich.patch(
        f"{BASIS}/mein-eintrag/", {"sichtbarkeit": "oeffentlich", "mit_bild": True}, format="json"
    )
    buero.post(f"{BASIS}/personen/{person['id']}/foto/", {"foto": _bild("blue")})
    sicht = _sicht(_client())[0]["person"]
    assert sicht["name"] and sicht["foto"] is None


def test_buero_kann_nicht_fuer_mitglieder_zustimmen(buero, amira):
    person = _person(buero, amira[1])
    pfad = f"{BASIS}/personen/{person['id']}/"
    assert buero.patch(pfad, {"zustimmung": True}, format="json").status_code == 403
    ohne_konto = buero.post(f"{BASIS}/personen/", {"name": "Sami Extern"}).data
    _knoten(buero, person=ohne_konto["id"])
    _veroeffentliche(buero)
    assert _sicht(_client())[0]["person"] is None
    buero.patch(f"{BASIS}/personen/{ohne_konto['id']}/", {"zustimmung": True}, format="json")
    assert _sicht(_client())[0]["person"]["name"] == "Sami Extern"


def test_kein_text_als_bild(buero, amira):
    person = _person(buero, amira[1])
    datei = SimpleUploadedFile("x.png", b"<script>", content_type="image/png")
    assert buero.post(f"{BASIS}/personen/{person['id']}/foto/", {"foto": datei}).status_code == 400


def test_baum_ohne_kreis_mit_reihenfolge(buero):
    a = _knoten(buero, titel_de="A")
    b = _knoten(buero, titel_de="B", parent=a["id"])
    c = _knoten(buero, titel_de="C", parent=a["id"])
    kreis = buero.patch(f"{BASIS}/knoten/{a['id']}/", {"parent": b["id"]}, format="json")
    assert kreis.status_code == 400
    assert buero.delete(f"{BASIS}/knoten/{a['id']}/").status_code == 400
    buero.post(f"{BASIS}/knoten/{c['id']}/verschieben/", {"richtung": "hoch"})
    assert [k["titel_de"] for k in _sicht(buero, entwurf=1)] == ["A", "C", "B"]
    buero.patch(f"{BASIS}/knoten/{b['id']}/", {"parent": c["id"]}, format="json")
    assert _sicht(buero, entwurf=1)[2]["parent"] == c["id"]


def test_frueheren_stand_wiederherstellen(buero):
    a = _knoten(buero, titel_de="Alt")
    _knoten(buero, titel_de="Kind", parent=a["id"])
    alt = _veroeffentliche(buero)
    buero.patch(f"{BASIS}/knoten/{a['id']}/", {"titel_de": "Neu"}, format="json")
    _veroeffentliche(buero)
    assert buero.post(f"{BASIS}/staende/{alt['id']}/wiederherstellen/").status_code == 200
    assert _sicht(_client())[0]["titel_de"] == "Neu"  # noch nicht veröffentlicht
    assert [k["titel_de"] for k in _sicht(buero, entwurf=1)] == ["Alt", "Kind"]
    assert OrgaStand.objects.count() == 2


def test_initiativbewerbung(buero, amira):
    k = _knoten(buero, titel_de="HR-Assistenz", art="frei", ausschreibung="initiativ")
    pfad = f"{BASIS}/organigramm/{k['id']}/bewerben/"
    ich = _client(amira[0])
    assert ich.post(pfad, {}).status_code == 400  # nur Entwurf
    _veroeffentliche(buero)
    assert _client().post(pfad, {}).status_code == 401
    fan = User.objects.create_user(email="fan@example.de", password="Password123!", is_active=True)
    assert _client(fan).post(pfad, {}).status_code == 403
    assert ich.post(pfad, {"nachricht": "Ich <b>kann</b> das"}).status_code == 201
    angebot = HilfeAngebot.objects.get()
    assert angebot.titel == "Initiativbewerbung: HR-Assistenz"
    assert "<b>" not in angebot.beschreibung
    assert ich.post(pfad, {}).status_code == 400  # doppelt


def test_ausschreibung_wird_gesuch_und_schliesst_bei_besetzung(buero, amira):
    k = _knoten(buero, titel_de="HR-Leitung", art="frei", aufgaben_de=["Gespräche", " "])
    assert k["aufgaben_de"] == ["Gespräche"]
    pfad = f"{BASIS}/knoten/{k['id']}/"
    assert buero.post(f"{pfad}ausschreiben/", {"frist": "2020-01-01"}).status_code == 400
    assert buero.post(f"{pfad}ausschreiben/", {}, format="json").status_code == 200
    stelle = ProjetStelle.objects.get()
    assert stelle.projet_id is None and "Gespräche" in stelle.beschreibung
    assert buero.post(f"{pfad}ausschreiben/", {}, format="json").status_code == 400
    _veroeffentliche(buero)
    assert _sicht(_client())[0]["stelle"] is None  # nur für Mitglieder ausgeschrieben
    assert _sicht(_client(amira[0]))[0]["stelle"]["id"] == str(stelle.id)

    person = _person(buero, amira[1])
    buero.patch(pfad, {"art": "amt", "person": person["id"]}, format="json")
    _veroeffentliche(buero)
    stelle.refresh_from_db()
    assert stelle.status == "besetzt"
    assert OrgaKnoten.objects.get().stelle_id is None


def test_amtszeit_erinnert_einmal(buero, amira):
    person = _person(buero, amira[1])
    ende = timezone.localdate() + timedelta(days=30)
    k = _knoten(buero, titel_de="Kasse", person=person["id"], amtszeit_bis=ende.isoformat())
    mail.outbox.clear()
    assert erinnere_amtszeiten_task() == 1
    assert len(mail.outbox) == 1 and "Kasse" in mail.outbox[0].body
    assert erinnere_amtszeiten_task() == 0
    verlaengert = (ende + timedelta(days=10)).isoformat()
    buero.patch(f"{BASIS}/knoten/{k['id']}/", {"amtszeit_bis": verlaengert}, format="json")
    assert erinnere_amtszeiten_task() == 1


def test_export_pdf_und_png(buero, amira):
    a = _knoten(buero, titel_de="Vorstand", aufgaben_de=["Leitet <den> Verein"])
    for titel in ("HR", "Finanzen", "Technik", "Events", "Medien"):
        bereich = _knoten(buero, titel_de=titel, art="bereich", parent=a["id"])
        _knoten(buero, titel_de=f"{titel} Team", art="frei", parent=bereich["id"])
    _veroeffentliche(buero)
    ich = _client(amira[0])
    pdf = ich.get(f"{BASIS}/organigramm/export/?typ=pdf")
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    png = ich.get(f"{BASIS}/organigramm/export/?typ=png&sprache=fr")
    breite, hoehe = Image.open(io.BytesIO(png.content)).size
    assert breite > 800 and hoehe < 4000  # auf den Inhalt zugeschnitten
    assert _client().get(f"{BASIS}/organigramm/export/").status_code == 401


def test_entfernte_person_verliert_bild(buero, amira):
    person = _person(buero, amira[1])
    k = _knoten(buero, person=person["id"])
    buero.post(f"{BASIS}/personen/{person['id']}/foto/", {"foto": _bild()})
    _veroeffentliche(buero)
    buero.patch(f"{BASIS}/knoten/{k['id']}/", {"person": None}, format="json")
    _veroeffentliche(buero)
    assert not OrgaPerson.objects.get().foto


def test_anonymisierung_entfernt_name_und_bild(buero, amira):
    from apps.datenschutz.anonymisierung import anonymisiere

    person = _person(buero, amira[1])
    _knoten(buero, person=person["id"])
    _veroeffentliche(buero)
    chef = _user(Role.SUPER_ADMIN, "chef@example.de")[0]
    anonymisiere(amira[1], amira[0], durch=chef)
    assert not OrgaPerson.objects.exists()
    assert _sicht(buero)[0]["person"] is None
    assert _sicht(buero)[0]["besetzt"] is False


def test_deepl_fuellt_nur_leere_felder(buero):
    k = _knoten(buero, titel_de="Kasse", titel_fr="Trésorerie", aufgaben_de=["Belege"])
    with (
        patch("apps.uebersetzung.deepl.ist_aktiv", return_value=True),
        patch("apps.uebersetzung.deepl.uebersetzen", return_value=("Justificatifs", "de")),
    ):
        assert uebersetze_knoten_task(k["id"]) is True
    knoten = OrgaKnoten.objects.get()
    assert knoten.titel_fr == "Trésorerie" and knoten.aufgaben_fr == ["Justificatifs"]


def test_uebersetzung_nennt_deepl_die_quellsprache(buero, settings):
    """„Kasse“ allein hielt DeepL nicht für Deutsch und machte daraus „Chats“."""
    settings.DEEPL_API_KEY = "test:fx"
    k = _knoten(buero, titel_de="Kasse", aufgaben_de=["Zahlungen bestätigen"])
    with patch("apps.uebersetzung.deepl.requests.post") as post:
        post.return_value.json.return_value = {
            "translations": [{"text": "Trésorerie", "detected_source_language": "DE"}]
        }
        uebersetze_knoten_task(k["id"])
    titel, aufgabe = (a.kwargs["json"] for a in post.call_args_list)
    assert titel["text"] == ["Kasse"] and titel["source_lang"] == aufgabe["source_lang"] == "DE"
    assert "Zahlungen bestätigen" in titel["context"]
    assert OrgaKnoten.objects.get().titel_fr == "Trésorerie"


# --- Rechte (Rollenverwaltung) ----------------------------------------------------------------


def _rolle(role, name):
    return _client(_user(role, f"{name}@example.de")[0])


def test_startwerte_der_rollen():
    """Personal bearbeitet, Vorstand veröffentlicht, Finanzdirektor liest, Mitglied nichts."""
    rh, fin = _rolle(Role.RH, "rh"), _rolle(Role.DIR_FINANCIER, "fin")
    vorstand = _rolle(Role.BUREAU_ADMIN, "vorstand")
    k = _knoten(rh)
    assert rh.get(f"{BASIS}/staende/").status_code == 200
    assert rh.post(f"{BASIS}/staende/", {}).status_code == 403

    assert fin.get(f"{BASIS}/knoten/").status_code == 200
    assert len(_sicht(fin, entwurf=1)) == 1
    assert fin.patch(f"{BASIS}/knoten/{k['id']}/", {"titel_de": "X"}).status_code == 403
    assert fin.post(f"{BASIS}/personen/", {"name": "X"}).status_code == 403
    assert fin.post(f"{BASIS}/staende/", {}).status_code == 403

    stand = _veroeffentliche(vorstand)
    zurueck = f"{BASIS}/staende/{stand['id']}/wiederherstellen/"
    assert rh.post(zurueck).status_code == 403
    assert vorstand.post(zurueck).status_code == 200


def test_bitte_um_freigabe_geht_an_berechtigte():
    vorstand, _m = _user(Role.BUREAU_ADMIN, "vorstand@example.de")
    rh = _rolle(Role.RH, "rh")
    pfad = f"{BASIS}/knoten/freigabe/"
    assert rh.post(pfad).status_code == 400  # nichts geändert
    _knoten(rh)
    assert rh.post(pfad).data["empfaenger"] == 1
    assert Notification.objects.get(destinataire=vorstand).lien == "/admin/organigramm"
    assert rh.post(pfad).status_code == 400  # nicht zweimal hintereinander


def test_ausgeblendet_fuer_nicht_mitglieder_aber_eigener_eintrag_bleibt():
    from apps.rbac.models import ModuleVisibiliteMembre
    from apps.rbac.services import gate_nicht_mitglied, visibilite_effective

    fan = User.objects.create_user(email="fan@example.de", password="Password123!", is_active=True)
    assert visibilite_effective(fan)["verein"] is True
    ModuleVisibiliteMembre.objects.create(module="verein", visible_non_membre=False)
    assert gate_nicht_mitglied(fan, "/api/v1/verein/organigramm/") is False
    assert gate_nicht_mitglied(fan, "/api/v1/verein/mein-eintrag/") is True
    assert gate_nicht_mitglied(fan, "/api/v1/verein/ueber-uns/") is True


def test_texte_ueber_uns():
    pfad = f"{BASIS}/ueber-uns/"
    neu = {"texte": {"intro": {"de": "Hallo", "fr": "Bonjour"}}}
    assert _rolle(Role.RH, "rh").put(pfad, neu, format="json").status_code == 403
    assert _client().put(pfad, neu, format="json").status_code == 401
    vorstand = _rolle(Role.BUREAU_ADMIN, "vorstand")
    assert vorstand.put(pfad, neu, format="json").status_code == 200
    assert _client().get(pfad).data["texte"] == neu["texte"]  # öffentlich
    for falsch in ({"boese": {"de": "a", "fr": "b"}}, {"intro": {"de": "a", "fr": " "}}, {}):
        assert vorstand.put(pfad, {"texte": falsch}, format="json").status_code == 400
    vorstand.put(pfad, {"texte": {"intro": None}}, format="json")
    assert _client().get(pfad).data["texte"] == {}


def test_migration_laesst_eigene_einstellungen_stehen():
    from importlib import import_module

    from django.apps import apps as registry

    from apps.rbac.models import NiveauAcces, RoleModulePermission

    rechte = RoleModulePermission.objects.filter(module="page_organigramm")
    rechte.filter(role__slug="rh").update(niveau_acces=NiveauAcces.LECTURE)  # selbst gesetzt
    rechte.filter(role__slug="dir_financier").update(niveau_acces=NiveauAcces.LECTURE_ECRITURE)
    import_module("apps.rbac.migrations.0017_seed_rechte_unser_verein").seed(registry, None)
    werte = dict(rechte.values_list("role__slug", "niveau_acces"))
    assert werte["rh"] == NiveauAcces.LECTURE
    assert werte["dir_financier"] == NiveauAcces.LECTURE

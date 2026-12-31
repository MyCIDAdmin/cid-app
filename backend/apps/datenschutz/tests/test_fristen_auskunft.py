"""Löschfristen und Auskunft (30.12.2026)."""

import datetime
import io
import json
import zipfile
from types import SimpleNamespace

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import AuditLogEntry, User
from apps.datenschutz import auskunft, fristen
from apps.evenements.models import Covoiturage, Inscription
from apps.evenements.tests.factories import CovoiturageFactory, EvenementFactory, InscriptionFactory
from apps.membres.tests.factories import MembreFactory
from apps.support.models import Ticket
from config.privatbild import PrivatBildStorage

from .test_vollstaendig import _beziehungen

pytestmark = pytest.mark.django_db

# Die Person hat hier nur für andere oder den Verein gehandelt (geprüft, freigegeben, angelegt)
# oder das Feld ist ein technischer Nachweis. Neue Felder : in auskunft.QUELLEN aufnehmen oder hier
# eintragen.
FUNKTIONEN = (
    "_von",
    "_par",
    "_by",
    "_durch",
    "createur",
    "organisateur",
    "responsable",
    "bearbeiter",
    "verantwortlich",
    "bewerter",
    "akteur",
    "benutzer",
    "membres_selectionnes",
)
OHNE = {
    "accounts.EmailOTP.user",
    "cotisations.Zahlungsbestaetigung.von",
    "adhesions.FamilienErwachsener.registrierung_user",
    "admin.LogEntry.user",
    "aktivitaet.Auffaelligkeit.user",
    "aktivitaet.RechtePosition.user",
    "communaute.Conversation.membre_a",
    "communaute.Conversation.membre_b",
    "kalender.Terminumfrage.teilnehmer",
    "membres.Membre.user",
    "otp_totp.TOTPDevice.user",
    "support.TicketNachricht.autor",
    "token_blacklist.OutstandingToken.user",
    "wahlen.BekanntmachungFreigabe.user",
    "wahlen.EinspruchZustimmung.user",
    "wahlen.EntscheidungZustimmung.user",
    "wahlen.ProtokollUnterschrift.user",
    "wahlen.WahlFreigabe.user",
}


def test_jede_beziehung_ist_fuer_die_auskunft_eingeordnet():
    fehlt = set()
    for name in _beziehungen():
        label, feld = name.rsplit(".", 1)
        pfade = [p.split("__")[0] for p in auskunft.QUELLEN.get(label, [])]
        if feld not in pfade and name not in OHNE and not feld.endswith(FUNKTIONEN):
            fehlt.add(name)
    assert fehlt == set()
    assert {q.split(".")[0] for q in auskunft.QUELLEN} <= set(auskunft.BEREICHE)


def _konto():
    n = User.objects.count()
    return User.objects.create_user(
        email=f"p{n}@example.com", password="Richtig-Lang-123", is_active=True
    )


def _client(user):
    c = APIClient()
    c.force_authenticate(user)
    return c


def test_eigene_daten_nur_mit_passwort_und_ohne_geheimes():
    m = MembreFactory(cin="99998888", user=_konto())
    anderer = MembreFactory(nom="Fremdname")
    InscriptionFactory(membre=m)
    InscriptionFactory(membre=anderer)
    c = _client(m.user)
    assert c.post("/api/v1/datenschutz/mein/daten/", {"passwort": "falsch"}).status_code == 400
    r = c.post("/api/v1/datenschutz/mein/daten/", {"passwort": "Richtig-Lang-123"})
    assert r.status_code == 200
    z = zipfile.ZipFile(io.BytesIO(r.content))
    daten = json.loads(z.read("meine-daten.json"))["daten"]
    roh = z.read("meine-daten.json").decode() + z.read("meine-daten.html").decode()
    assert daten["Mitglied / Membre"][0]["cin"] == "99998888"
    assert m.nom in roh and "Fremdname" not in roh
    assert m.user.password not in roh and "notes_securite" not in roh
    assert sum(z.get("_art") == "evenements.Inscription" for b in daten.values() for z in b) == 1
    assert AuditLogEntry.objects.filter(action="eigene_daten_exportiert").exists()


def test_auskunft_nur_fuer_app_admin():
    m = MembreFactory(user=_konto())
    c = _client(m.user)
    r = c.post("/api/v1/datenschutz/auskunft/", {"membre": str(m.pk)}, format="json")
    assert r.status_code == 403


@pytest.fixture(autouse=True)
def speicher(monkeypatch):
    """Nachgebauter Bildspeicher : {Name: Datei}."""
    dateien = {}
    bucket = SimpleNamespace(
        objects=SimpleNamespace(
            filter=lambda Prefix: [o for k, o in dateien.items() if k.startswith(Prefix)]
        )
    )
    monkeypatch.setattr(PrivatBildStorage, "bucket", bucket)
    monkeypatch.setattr(PrivatBildStorage, "delete", lambda self, name: dateien.pop(name))
    return dateien


def test_verwaiste_bilder_verschwinden_benutzte_bleiben(speicher):
    alt = timezone.now() - datetime.timedelta(days=2)
    m = MembreFactory()
    type(m).objects.filter(pk=m.pk).update(photo="membres/1/neu.jpg")
    for name, zeit in (
        ("membres/1/neu.jpg", alt),
        ("membres/1/alt.jpg", alt),
        ("albums/2/gerade.jpg", timezone.now()),
        ("configuration-site/hero.jpg", alt),
    ):
        speicher[name] = SimpleNamespace(key=name, last_modified=zeit)
    assert fristen.anwenden()["bilder"] == 1
    assert "membres/1/alt.jpg" not in speicher and len(speicher) == 3


def test_fristen():
    heute = timezone.localdate()

    def anmeldung(tage):
        e = EvenementFactory(date_evenement=heute - datetime.timedelta(days=tage))
        return InscriptionFactory(
            evenement=e, regime_alimentaire="ohne_schwein", remarques="Allergie"
        )

    frisch, alt, uralt = anmeldung(10), anmeldung(40), anmeldung(4 * 365)
    CovoiturageFactory(date_trajet=heute - datetime.timedelta(days=4 * 365))
    neu = CovoiturageFactory()
    for tage in (10, 3 * 365):
        Ticket.objects.create(
            user=frisch.membre.user,
            betreff="x",
            geschlossen_am=timezone.now() - datetime.timedelta(days=tage),
        )
    ergebnis = fristen.anwenden()
    assert ergebnis == {
        "essenswuensche": 2,
        "nachweise": 0,
        "support": 1,
        "anmeldungen": 2,
        "bilder": 0,
    }
    frisch.refresh_from_db()
    alt.refresh_from_db()
    uralt.refresh_from_db()
    assert frisch.remarques == "Allergie"
    assert alt.remarques == "" and alt.membre_id
    assert uralt.membre_id is None and Inscription.objects.count() == 3
    assert list(Covoiturage.objects.all()) == [neu]
    assert Ticket.objects.count() == 1
    assert not any(fristen.anwenden().values())

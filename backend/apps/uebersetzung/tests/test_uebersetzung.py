"""Tests der automatischen Übersetzung (DeepL wird gemockt — kein Netzwerkzugriff)."""

from decimal import Decimal  # noqa: F401
from unittest.mock import patch

import pytest
from django.test import override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.evenements.tests.factories import EvenementFactory
from apps.uebersetzung import deepl
from apps.uebersetzung.models import Uebersetzung
from apps.uebersetzung.services import manuell_speichern, uebersetze_objekt, uebersetzungen_von

pytestmark = pytest.mark.django_db


def _fake(text, ziel, *, html=False):
    # Original ist Französisch ; Übersetzung = "[ziel] text", Quellsprache fr.
    return f"[{ziel}] {text}", "fr"


def test_ohne_schluessel_inaktiv():
    ev = EvenementFactory(description="Bonjour")
    assert not deepl.ist_aktiv()
    assert uebersetze_objekt(ev) == 0
    assert Uebersetzung.objects.count() == 0


@override_settings(DEEPL_API_KEY="test:fx")
def test_uebersetzt_in_andere_sprachen_und_merkt_originalsprache():
    ev = EvenementFactory(titre="Match", description="Bonjour")
    with patch("apps.uebersetzung.services.deepl.uebersetzen", side_effect=_fake) as mock:
        uebersetze_objekt(ev)
        erster_lauf = mock.call_count
        uebersetze_objekt(ev)  # nichts geändert -> keine neuen API-Aufrufe
        assert mock.call_count == erster_lauf
    ergebnis = uebersetzungen_von(ev)
    assert ergebnis["description"]["de"] == "[de] Bonjour"
    assert ergebnis["description"]["ar"] == "[ar] Bonjour"
    # Französisch ist die Originalsprache: Originaltext wird als aktuell vermerkt.
    assert ergebnis["description"]["fr"] == "Bonjour"


@override_settings(DEEPL_API_KEY="test:fx")
def test_geaenderter_text_macht_alte_uebersetzung_ungueltig_und_wird_neu_uebersetzt():
    ev = EvenementFactory(description="Bonjour")
    with patch("apps.uebersetzung.services.deepl.uebersetzen", side_effect=_fake):
        uebersetze_objekt(ev)
        ev.description = "Salut"
        ev.save()
        assert "description" not in uebersetzungen_von(ev) or (
            "de" not in uebersetzungen_von(ev)["description"]
        )
        uebersetze_objekt(ev)
    assert uebersetzungen_von(ev)["description"]["de"] == "[de] Salut"


@override_settings(DEEPL_API_KEY="test:fx")
def test_manuelle_korrektur_bleibt_bei_unveraendertem_original():
    ev = EvenementFactory(description="Bonjour")
    with patch("apps.uebersetzung.services.deepl.uebersetzen", side_effect=_fake):
        uebersetze_objekt(ev)
        manuell_speichern(ev, "description", "de", "Guten Tag")
        uebersetze_objekt(ev)
    assert uebersetzungen_von(ev)["description"]["de"] == "Guten Tag"
    assert Uebersetzung.objects.get(feld="description", sprache="de").automatisch is False


def test_serializer_enthaelt_uebersetzungen():
    from apps.evenements.serializers import EvenementSerializer

    ev = EvenementFactory(description="Bonjour")
    manuell_speichern(ev, "description", "de", "Guten Tag")
    daten = EvenementSerializer(ev).data
    assert daten["uebersetzungen"]["description"]["de"] == "Guten Tag"


def _admin(role=Role.BUREAU_ADMIN, email="uebers@example.de"):
    return User.objects.create_user(email=email, password="Password123!", role=role, is_active=True)


def test_verwaltungs_api_lesen_und_manuell_aendern():
    ev = EvenementFactory(description="Bonjour")
    client = APIClient()
    client.force_authenticate(user=_admin())
    url = reverse("uebersetzung:objekt", args=["evenements.evenement", str(ev.pk)])
    antwort = client.get(url)
    assert antwort.status_code == 200
    assert {f["feld"] for f in antwort.json()["felder"]} == {"titre", "description"}
    antwort = client.put(
        url, {"feld": "description", "sprache": "ar", "text": "مرحبا"}, format="json"
    )
    assert antwort.status_code == 200
    beschr = next(f for f in antwort.json()["felder"] if f["feld"] == "description")
    assert beschr["sprachen"]["ar"] == {"text": "مرحبا", "automatisch": False}


def test_verwaltungs_api_verboten_fuer_mitglied_und_unbekanntes_modell():
    ev = EvenementFactory()
    client = APIClient()
    client.force_authenticate(user=_admin(Role.MEMBRE, "m-uebers@example.de"))
    url = reverse("uebersetzung:objekt", args=["evenements.evenement", str(ev.pk)])
    assert client.get(url).status_code == 403
    client.force_authenticate(user=_admin(email="a2-uebers@example.de"))
    assert client.get(reverse("uebersetzung:objekt", args=["auth.user", "1"])).status_code == 404


def test_neu_uebersetzen_ohne_schluessel_400():
    ev = EvenementFactory()
    client = APIClient()
    client.force_authenticate(user=_admin())
    url = reverse("uebersetzung:neu", args=["evenements.evenement", str(ev.pk)])
    assert client.post(url).status_code == 400


@override_settings(DEEPL_API_KEY="test:fx")
def test_rabatt_bezeichnung_wird_uebersetzt_und_von_der_api_geliefert():
    from apps.adhesions.serializers import RabaisOffreSerializer
    from apps.adhesions.tests.factories import RabaisOffreFactory

    rabais = RabaisOffreFactory(label_fr="Étudiant", instructions_fr="Carte étudiante")
    with patch("apps.uebersetzung.services.deepl.uebersetzen", side_effect=_fake):
        uebersetze_objekt(rabais)
    daten = RabaisOffreSerializer(rabais).data
    assert daten["uebersetzungen"]["label_fr"]["de"] == "[de] Étudiant"
    assert daten["uebersetzungen"]["instructions_fr"]["ar"] == "[ar] Carte étudiante"


@override_settings(DEEPL_API_KEY="test:fx")
def test_nachholen_uebersetzt_bestehende_objekte():
    from django.core.management import call_command

    from apps.adhesions.tests.factories import OffreAdhesionFactory

    offre = OffreAdhesionFactory(nom="Plus")
    with patch("apps.uebersetzung.services.deepl.uebersetzen", side_effect=_fake):
        call_command("uebersetzung_nachholen", "adhesions.offreadhesion")
    assert uebersetzungen_von(offre)["nom"]["de"] == "[de] Plus"


def test_nachholen_ohne_schluessel_bricht_ab():
    from django.core.management import CommandError, call_command

    with pytest.raises(CommandError):
        call_command("uebersetzung_nachholen")


# --- Vorteile (Liste im Angebot) --------------------------------------------------------------


def _angebot(**kw):
    from apps.adhesions.tests.factories import OffreAdhesionFactory

    return OffreAdhesionFactory(avantages=[{"ordre": 1, "texte_fr": "Karte"}], **kw)


@override_settings(DEEPL_API_KEY="test:fx")
def test_vorteile_werden_uebersetzt_auch_geerbt_und_in_bestehenden_mitgliedschaften():
    from apps.adhesions.serializers import OffreAdhesionSerializer, SouscriptionSerializer
    from apps.adhesions.tests.factories import OffreAdhesionFactory, SouscriptionFactory

    basic = _angebot()
    plus = OffreAdhesionFactory(campagne=basic.campagne, basiert_auf=basic)
    alt = SouscriptionFactory(offre=basic, campagne=basic.campagne)
    alt.snapshot_avantages = basic.avantages
    alt.save()
    with patch("apps.uebersetzung.services.deepl.uebersetzen", side_effect=_fake) as mock:
        uebersetze_objekt(basic)
        aufrufe = mock.call_count
        uebersetze_objekt(basic)
        assert mock.call_count == aufrufe
    erwartet = {"texte_fr": {"de": "[de] Karte", "fr": "Karte", "ar": "[ar] Karte"}}
    assert OffreAdhesionSerializer(basic).data["avantages"][0]["uebersetzungen"] == erwartet
    assert OffreAdhesionSerializer(plus).data["vorteile_geerbt"][0]["uebersetzungen"] == erwartet
    snapshot = SouscriptionSerializer(alt).data["snapshot_avantages"]
    assert snapshot[0]["uebersetzungen"] == erwartet
    basic.refresh_from_db()
    assert "uebersetzungen" not in basic.avantages[0]


@override_settings(DEEPL_API_KEY="test:fx")
def test_vorteil_von_hand_uebersetzen_und_korrektur_behalten():
    angebot = _angebot()
    client = APIClient()
    client.force_authenticate(_admin())
    url = reverse("uebersetzung:objekt", args=["adhesions.offreadhesion", angebot.pk])
    feld = client.get(url).data["felder"][-1]
    assert feld["original"] == "Karte" and feld["sprachen"]["fr"]["text"] == ""
    antwort = client.put(
        url, {"feld": feld["feld"], "sprache": "fr", "text": "Carte"}, format="json"
    )
    assert antwort.status_code == 200
    assert antwort.data["felder"][-1]["sprachen"]["fr"] == {"text": "Carte", "automatisch": False}
    with patch("apps.uebersetzung.services.deepl.uebersetzen", side_effect=_fake):
        uebersetze_objekt(angebot)
    assert client.get(url).data["felder"][-1]["sprachen"]["fr"]["text"] == "Carte"
    leer = client.put(url, {"feld": feld["feld"], "sprache": "fr", "text": ""}, format="json")
    assert leer.data["felder"][-1]["sprachen"]["fr"]["text"] == ""


def test_uebersetzung_wird_nicht_im_angebot_gespeichert():
    from apps.adhesions.vorteile import pruefe_vorteile

    wert = [{"ordre": 1, "texte_fr": "Karte", "uebersetzungen": {"texte_fr": {"fr": "Carte"}}}]
    assert "uebersetzungen" not in pruefe_vorteile(wert)[0]

"""Tests — Vorteile eines Angebots mit Symbol und Ziel (apps.adhesions.vorteile)."""

import pytest
from django.urls import reverse
from rest_framework import serializers
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.adhesions.tests.factories import OffreAdhesionFactory
from apps.adhesions.vorteile import ICONS, MAX_VORTEILE, ZIELE, alle_vorteile, pruefe_vorteile
from apps.membres.tests.factories import MembreFactory

pytestmark = pytest.mark.django_db


def _url(offre):
    return reverse("adhesions:offre-detail", args=[offre.id])


def _admin_client(email="admin-vorteile@example.de"):
    user = User.objects.create_user(
        email=email, password="Password123!", role=Role.BUREAU_ADMIN, is_active=True
    )
    MembreFactory(user=user)
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def test_listen_sind_eindeutig_und_nicht_leer():
    assert len(ICONS) == len(set(ICONS)) > 0
    assert len(ZIELE) == len(set(ZIELE)) > 0
    assert "check" in ICONS  # Standard-Symbol für alte Vorteile


def test_pruefe_vorteile_bereinigt_und_vergibt_reihenfolge():
    ergebnis = pruefe_vorteile(
        [
            {"texte_fr": "  Mitgliederpreis im Shop  ", "icone": "bag", "ziel": "shop"},
            {"texte_fr": "Stimmrecht", "ordre": 7},
        ]
    )
    assert ergebnis[0] == {
        "texte_fr": "Mitgliederpreis im Shop",
        "icone": "bag",
        "ziel": "shop",
        "ordre": 1,
    }
    assert ergebnis[1]["ordre"] == 7
    assert ergebnis[1]["icone"] == ""
    assert ergebnis[1]["ziel"] == ""


def test_pruefe_vorteile_laesst_uebersetzungsfelder_unberuehrt():
    ergebnis = pruefe_vorteile([{"ordre": 1, "texte_fr": "A", "texte_de": "B", "texte_ar": "C"}])
    assert ergebnis[0]["texte_de"] == "B"
    assert ergebnis[0]["texte_ar"] == "C"


@pytest.mark.parametrize(
    "wert",
    [
        "kein Liste",
        ["kein Objekt"],
        [{"texte_fr": ""}],
        [{"texte_fr": "   "}],
        [{"ordre": 1}],
        [{"texte_fr": "x" * 201}],
        [{"texte_fr": "A", "icone": "neon"}],
        [{"texte_fr": "A", "ziel": "https://example.org"}],
        [{"texte_fr": "A", "ordre": "eins"}],
        [{"texte_fr": "A", "ordre": True}],
        [{"texte_fr": "A"}] * (MAX_VORTEILE + 1),
    ],
)
def test_pruefe_vorteile_lehnt_ungueltiges_ab(wert):
    with pytest.raises(serializers.ValidationError):
        pruefe_vorteile(wert)


def test_verwaltung_speichert_vorteile_mit_symbol_und_ziel():
    offre = OffreAdhesionFactory()
    client = _admin_client()

    antwort = client.patch(
        _url(offre),
        {
            "avantages": [
                {"ordre": 1, "texte_fr": "Mitgliederpreis im Shop", "icone": "bag", "ziel": "shop"},
                {
                    "ordre": 2,
                    "texte_fr": "Vorrang bei Tickets",
                    "icone": "ticket",
                    "ziel": "tickets",
                },
                {"ordre": 3, "texte_fr": "Stimmrecht"},
            ]
        },
        format="json",
    )

    assert antwort.status_code == 200, antwort.data
    offre.refresh_from_db()
    assert [(v["icone"], v["ziel"]) for v in offre.avantages] == [
        ("bag", "shop"),
        ("ticket", "tickets"),
        ("", ""),
    ]
    assert antwort.data["avantages"][0]["ziel"] == "shop"


def test_verwaltung_lehnt_unbekanntes_symbol_oder_ziel_ab():
    offre = OffreAdhesionFactory()
    vorher = list(offre.avantages)
    client = _admin_client("admin-vorteile-2@example.de")

    for eintrag in (
        {"ordre": 1, "texte_fr": "A", "icone": "neon"},
        {"ordre": 1, "texte_fr": "A", "ziel": "/admin/roles"},
    ):
        antwort = client.patch(_url(offre), {"avantages": [eintrag]}, format="json")
        assert antwort.status_code == 400, antwort.data

    offre.refresh_from_db()
    assert offre.avantages == vorher


def test_alte_vorteile_ohne_symbol_bleiben_lesbar():
    offre = OffreAdhesionFactory()  # Factory-Vorteil ohne icone/ziel
    antwort = _admin_client("admin-vorteile-3@example.de").get(_url(offre))
    assert antwort.status_code == 200
    assert antwort.data["avantages"][0]["texte_fr"] == "Accès club"


def _kette():
    basic = OffreAdhesionFactory(
        nom="Basic",
        avantages=[{"ordre": 2, "texte_fr": "Shop"}, {"ordre": 1, "texte_fr": "Tickets"}],
    )
    plus = OffreAdhesionFactory(
        nom="Plus",
        campagne=basic.campagne,
        basiert_auf=basic,
        avantages=[{"ordre": 1, "texte_fr": "CA-Mitgliedschaft"}],
    )
    gold = OffreAdhesionFactory(
        nom="Gold",
        campagne=basic.campagne,
        basiert_auf=plus,
        avantages=[{"ordre": 1, "texte_fr": "Trikot"}, {"ordre": 2, "texte_fr": "shop "}],
    )
    return basic, plus, gold


def test_erben_ueber_mehrere_stufen_ohne_doppelte():
    _, plus, gold = _kette()
    assert [v["texte_fr"] for v in alle_vorteile(plus)] == ["Tickets", "Shop", "CA-Mitgliedschaft"]
    # „Shop“ nennt Gold selbst : er erscheint nur einmal, an der eigenen Stelle.
    assert [(v["ordre"], v["texte_fr"]) for v in alle_vorteile(gold)] == [
        (1, "Tickets"),
        (2, "CA-Mitgliedschaft"),
        (3, "Trikot"),
        (4, "shop "),
    ]


def test_erben_folgt_spaeteren_aenderungen_und_steht_in_der_api():
    basic, plus, _ = _kette()
    client = _admin_client("erben-1@example.de")
    client.patch(
        _url(basic), {"avantages": [{"ordre": 1, "texte_fr": "Neu"}], "visible": False}, "json"
    )
    daten = client.get(_url(plus)).data
    assert daten["basis_nom"] == "Basic"
    assert [v["texte_fr"] for v in daten["vorteile_geerbt"]] == ["Neu"]
    assert [v["texte_fr"] for v in daten["avantages"]] == ["CA-Mitgliedschaft"]
    assert client.get(_url(basic)).data["basis_nom"] == ""


def test_erben_lehnt_kreis_fremde_kampagne_und_familienpaket_ab():
    basic, plus, gold = _kette()
    paket = OffreAdhesionFactory(campagne=basic.campagne, ist_familienpaket=True)
    fremd = OffreAdhesionFactory()
    client = _admin_client("erben-2@example.de")
    for angebot, basis in ((basic, basic), (basic, gold), (basic, fremd), (gold, paket)):
        antwort = client.patch(_url(angebot), {"basiert_auf": str(basis.pk)}, format="json")
        assert antwort.status_code == 400, antwort.data
        assert "basiert_auf" in antwort.data["details"]
    antwort = client.patch(_url(plus), {"basiert_auf": None}, format="json")
    assert antwort.status_code == 200
    assert antwort.data["vorteile_geerbt"] == []


def test_basisangebot_laesst_sich_nicht_loeschen():
    basic, _, gold = _kette()
    client = _admin_client("erben-3@example.de")
    antwort = client.delete(_url(basic))
    assert antwort.status_code == 400
    assert "Plus" in str(antwort.data)
    assert client.delete(_url(gold)).status_code == 204

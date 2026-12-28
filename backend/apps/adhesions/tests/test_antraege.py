"""Tests — Upgrade und weitere Personen (apps.adhesions.antraege)."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.adhesions.models import (
    AntragStatus,
    MitgliedschaftsAntrag,
    RabaisOffre,
    Souscription,
    StatutCampagne,
    StatutSouscription,
    TypeRabais,
)
from apps.adhesions.services import synchroniser_cotisation
from apps.adhesions.tests.factories import CampagneAdhesionFactory, OffreAdhesionFactory
from apps.cotisations.models import StatutCotisation
from apps.cotisations.notifications import notifier_paiement_confirme
from apps.membres.models import HistoriqueStatutMembre
from apps.membres.tests.factories import MembreFactory

pytestmark = pytest.mark.django_db


def _client(user):
    c = APIClient()
    c.force_authenticate(user=user)
    return c


def _user(email, role=Role.MEMBRE):
    user = User.objects.create_user(email=email, password="Password123!", role=role, is_active=True)
    return user, MembreFactory(user=user, email=email)


@pytest.fixture
def welt():
    heute = timezone.localdate()
    k = CampagneAdhesionFactory(
        statut=StatutCampagne.PUBLIEE,
        annee=heute.year,
        date_debut=heute - timedelta(days=30),
        date_fin=heute + timedelta(days=300),
    )
    basic = OffreAdhesionFactory(campagne=k, nom="Basic", prix_plein=Decimal("80"))
    plus = OffreAdhesionFactory(
        campagne=k, nom="Plus", prix_plein=Decimal("120"), upgrade_moeglich=True
    )
    gold = OffreAdhesionFactory(campagne=k, nom="Gold", prix_plein=Decimal("1000"))
    junior = OffreAdhesionFactory(
        campagne=k,
        nom="Junior",
        prix_plein=Decimal("20"),
        condition_age_min=12,
        condition_age_max=17,
        fuer_weitere_personen=True,
    )
    user, membre = _user("mitglied@example.de")
    s = Souscription.objects.create(
        membre=membre,
        offre=basic,
        campagne=k,
        prix_paye=Decimal("80"),
        statut=StatutSouscription.PAYEE,
    )
    return dict(
        k=k, basic=basic, plus=plus, gold=gold, junior=junior, user=user, membre=membre, s=s
    )


def _url(s):
    return reverse("adhesions:antraege", args=[s.pk])


def _kind(welt, **extra):
    return {
        "art": "kind",
        "offre": str(welt["junior"].pk),
        "vorname": "Lina",
        "nachname": "Test",
        "geburtsjahr": welt["k"].annee - 13,
        "beziehung": "kind",
        "einwilligung": True,
        **extra,
    }


def _zahlen(cotisation):
    cotisation.statut = StatutCotisation.PAYEE
    cotisation.save()
    with TestCase.captureOnCommitCallbacks(execute=True):
        notifier_paiement_confirme(cotisation)


def test_uebersicht_zeigt_nur_freigegebene_angebote(welt):
    d = _client(welt["user"]).get(_url(welt["s"])).data
    assert [(u["offre"], u["aufpreis"]) for u in d["upgrades"]] == [(str(welt["plus"].pk), "40.00")]
    assert d["personen_angebote"] == [str(welt["junior"].pk)]


def test_upgrade_kostet_die_differenz_und_gilt_erst_nach_zahlung(welt):
    s = welt["s"]
    c = _client(welt["user"])
    r = c.post(_url(s), {"art": "upgrade", "offre": str(welt["plus"].pk)}, format="json")
    assert r.status_code == 201, r.data
    antrag = s.antraege.get()
    assert antrag.status == AntragStatus.ZAHLUNG_OFFEN
    assert antrag.cotisation.montant == Decimal("40.00")
    s.refresh_from_db()
    assert s.offre == welt["basic"]
    # Kein zweiter offener Antrag.
    zweiter = c.post(_url(s), {"art": "upgrade", "offre": str(welt["plus"].pk)}, format="json")
    assert zweiter.status_code == 400

    _zahlen(antrag.cotisation)
    notifier_paiement_confirme(antrag.cotisation)  # wiederholt : keine Wirkung
    s.refresh_from_db()
    assert (s.offre, s.prix_paye) == (welt["plus"], Decimal("120.00"))
    assert s.snapshot_avantages == welt["plus"].avantages
    assert c.get(_url(s)).data["upgrades"] == []


def test_upgrade_uebernimmt_den_studierendenrabatt(welt):
    s = welt["s"]
    for offre in (welt["basic"], welt["plus"]):
        RabaisOffre.objects.create(
            offre=offre,
            type_rabais=TypeRabais.ETUDIANT,
            label_fr="Étudiants",
            montant_reduction=Decimal("30"),
        )
    s.rabais = welt["basic"].rabais.get()
    s.prix_paye = Decimal("50")
    s.save()
    d = _client(welt["user"]).get(_url(s)).data
    assert (d["upgrades"][0]["aufpreis"], d["upgrades"][0]["rabatt"]) == ("40.00", "etudiant")


def test_nicht_freigegebenes_oder_fremdes_upgrade_wird_abgelehnt(welt):
    c = _client(welt["user"])
    for ziel in (welt["gold"], welt["junior"], OffreAdhesionFactory(upgrade_moeglich=True)):
        r = c.post(_url(welt["s"]), {"art": "upgrade", "offre": str(ziel.pk)}, format="json")
        assert r.status_code == 400
    fremd, _ = _user("fremd@example.de")
    assert _client(fremd).get(_url(welt["s"])).status_code == 404
    welt["k"].statut = StatutCampagne.CLOTUREE
    welt["k"].save()
    d = c.get(_url(welt["s"])).data
    assert (d["upgrades"], d["personen_angebote"]) == ([], [])


def test_kinder_auf_einer_rechnung_mit_eigener_karte(welt):
    s = welt["s"]
    c = _client(welt["user"])
    r = c.post(_url(s), {"personen": [_kind(welt), _kind(welt, vorname="Sami")]}, format="json")
    assert r.status_code == 201, r.data
    cotisations = {a.cotisation for a in s.antraege.all()}
    assert len(cotisations) == 1
    rechnung = cotisations.pop()
    assert rechnung.montant == Decimal("40.00")
    assert "Lina" not in rechnung.libelle
    assert s.kinder.count() == 0

    _zahlen(rechnung)
    s.refresh_from_db()
    nr = welt["membre"].numero_membre
    assert sorted(s.kinder.values_list("vorname", "kartennummer")) == [
        ("Lina", f"{nr}-J1"),
        ("Sami", f"{nr}-J2"),
    ]
    assert (s.prix_paye, s.familien_gesamtpreis) == (Decimal("120.00"), Decimal("120.00"))
    assert s.offre == welt["basic"]
    assert not MitgliedschaftsAntrag.objects.exclude(vorname="").exists()
    # Danach ist ein Upgrade weiterhin möglich und kostet die Differenz zum eigenen Beitrag.
    assert c.get(_url(s)).data["upgrades"][0]["aufpreis"] == "40.00"


@pytest.mark.parametrize(
    "extra",
    [
        {"einwilligung": False},
        {"geburtsjahr": 1990},
        {"vorname": ""},
        {"art": "hund"},
        {"offre": "unsinn"},
    ],
)
def test_kind_ungueltig(welt, extra):
    r = _client(welt["user"]).post(
        _url(welt["s"]), {"personen": [_kind(welt, **extra)]}, format="json"
    )
    assert r.status_code == 400
    assert not MitgliedschaftsAntrag.objects.exists()


def test_kind_zu_jung_fuer_das_angebot_und_doppelt(welt):
    c = _client(welt["user"])
    zu_jung = _kind(welt, geburtsjahr=welt["k"].annee - 5)
    assert c.post(_url(welt["s"]), {"personen": [zu_jung]}, format="json").status_code == 400
    doppelt = {"personen": [_kind(welt), _kind(welt, vorname="lina")]}
    assert c.post(_url(welt["s"]), doppelt, format="json").status_code == 400
    assert not MitgliedschaftsAntrag.objects.exists()


def test_erwachsene_person_wird_nach_zahlung_eingeladen(welt, mailoutbox):
    s = welt["s"]
    welt["basic"].fuer_weitere_personen = True
    welt["basic"].save()
    person = {
        "art": "erwachsener",
        "offre": str(welt["basic"].pk),
        "vorname": "Amal",
        "nachname": "Test",
        "email": "amal@example.de",
        "beziehung": "ehepartner",
    }
    c = _client(welt["user"])
    nur_kinder = {**person, "offre": str(welt["junior"].pk)}
    assert c.post(_url(s), {"personen": [nur_kinder]}, format="json").status_code == 400
    assert c.post(_url(s), {"personen": [person]}, format="json").status_code == 201
    assert not mailoutbox
    _zahlen(s.antraege.get().cotisation)
    e = s.erwachsene.get()
    assert e.status == "eingeladen"
    assert [m.to for m in mailoutbox if "Einladung zur Mitgliedschaft" in m.subject] == [
        ["amal@example.de"]
    ]

    from apps.adhesions.familie import einladung_annehmen

    _, amal = _user("amal@example.de")
    einladung_annehmen(e, amal)
    s.refresh_from_db()
    ihre = Souscription.objects.get(membre=amal)
    # Die Summe aller Mitgliedschaften bleibt der gezahlte Betrag.
    assert (s.prix_paye, ihre.prix_paye) == (Decimal("80.00"), Decimal("80.00"))

    # Ihr eigenes Upgrade zahlt sie selbst, die Hauptperson bleibt unberührt.
    cc = _client(amal.user)
    cc.post(_url(ihre), {"art": "upgrade", "offre": str(welt["plus"].pk)}, format="json")
    _zahlen(ihre.antraege.get().cotisation)
    ihre.refresh_from_db()
    s.refresh_from_db()
    assert (ihre.offre, ihre.prix_paye) == (welt["plus"], Decimal("120.00"))
    assert s.prix_paye == Decimal("80.00")


def test_vor_der_eigenen_zahlung_kommt_alles_auf_eine_rechnung(welt):
    s = welt["s"]
    s.statut = StatutSouscription.EN_ATTENTE_PAIEMENT
    s.save()
    synchroniser_cotisation(s)
    c = _client(welt["user"])
    assert c.get(_url(s)).data["upgrades"] == []
    c.post(_url(s), {"personen": [_kind(welt)]}, format="json")
    s.refresh_from_db()
    assert s.cotisation.montant == Decimal("100.00")
    antrag = s.antraege.get()
    assert antrag.cotisation == s.cotisation

    # Zurückziehen senkt den Betrag wieder.
    assert c.delete(reverse("adhesions:antrag", args=[antrag.pk])).status_code == 204
    s.cotisation.refresh_from_db()
    assert s.cotisation.montant == Decimal("80.00")

    c.post(_url(s), {"personen": [_kind(welt)]}, format="json")
    s.cotisation.refresh_from_db()
    _zahlen(s.cotisation)
    s.refresh_from_db()
    assert s.statut == StatutSouscription.PAYEE
    assert (s.kinder.count(), s.prix_paye) == (1, Decimal("100.00"))


def test_storno_der_anmeldung_zieht_antraege_zurueck(welt):
    s = welt["s"]
    s.statut = StatutSouscription.EN_ATTENTE_PAIEMENT
    s.save()
    synchroniser_cotisation(s)
    c = _client(welt["user"])
    c.post(_url(s), {"personen": [_kind(welt)]}, format="json")
    assert c.post(reverse("adhesions:souscription-annuler", args=[s.pk])).status_code == 200
    antrag = s.antraege.get()
    assert (antrag.status, antrag.vorname) == (AntragStatus.STORNIERT, "")


def test_eigene_rechnung_wird_beim_zurueckziehen_angepasst(welt):
    s = welt["s"]
    c = _client(welt["user"])
    c.post(_url(s), {"personen": [_kind(welt), _kind(welt, vorname="Sami")]}, format="json")
    erster, zweiter = s.antraege.all()
    fremd, _ = _user("fremd@example.de")
    url = reverse("adhesions:antrag", args=[erster.pk])
    assert _client(fremd).delete(url).status_code == 404
    c.delete(url)
    zweiter.cotisation.refresh_from_db()
    assert zweiter.cotisation.montant == Decimal("20.00")
    c.delete(reverse("adhesions:antrag", args=[zweiter.pk]))
    zweiter.cotisation.refresh_from_db()
    assert zweiter.cotisation.statut == StatutCotisation.ANNULEE


def test_buero_muss_zustimmen(welt):
    s = welt["s"]
    welt["plus"].buero_zustimmung = True
    welt["plus"].save()
    c = _client(welt["user"])
    c.post(_url(s), {"art": "upgrade", "offre": str(welt["plus"].pk)}, format="json")
    antrag = s.antraege.get()
    assert (antrag.status, antrag.cotisation) == (AntragStatus.BEANTRAGT, None)

    entscheiden = reverse("adhesions:antrag-entscheiden", args=[antrag.pk])
    assert c.post(entscheiden, {"zustimmen": True}, format="json").status_code == 403
    assert c.get(reverse("adhesions:antraege-buero")).status_code == 403

    rh, _ = _user("rh@example.de", Role.RH)
    b = _client(rh)
    assert [a["angebot"] for a in b.get(reverse("adhesions:antraege-buero")).data] == ["Plus"]
    assert b.post(entscheiden, {"zustimmen": False}, format="json").status_code == 400
    assert b.post(entscheiden, {"zustimmen": True}, format="json").status_code == 204
    antrag.refresh_from_db()
    assert antrag.cotisation.montant == Decimal("40.00")
    assert b.post(entscheiden, {"zustimmen": True}, format="json").status_code == 400
    assert b.get(reverse("adhesions:antraege-buero")).data == []


def test_ablehnung_mit_grund(welt):
    welt["plus"].buero_zustimmung = True
    welt["plus"].save()
    c = _client(welt["user"])
    c.post(_url(welt["s"]), {"art": "upgrade", "offre": str(welt["plus"].pk)}, format="json")
    antrag = welt["s"].antraege.get()
    rh, _ = _user("rh@example.de", Role.RH)
    _client(rh).post(
        reverse("adhesions:antrag-entscheiden", args=[antrag.pk]),
        {"zustimmen": False, "grund": "Nachweis fehlt"},
        format="json",
    )
    d = c.get(_url(welt["s"])).data
    assert (d["antraege"][0]["status"], d["antraege"][0]["ablehnungsgrund"]) == (
        "abgelehnt",
        "Nachweis fehlt",
    )
    # Danach ist ein neuer Antrag möglich.
    neu = c.post(_url(welt["s"]), {"art": "upgrade", "offre": str(welt["plus"].pk)}, format="json")
    assert neu.status_code == 201


def test_zahlung_fuer_das_folgejahr_zaehlt_fuer_das_kampagnenjahr(welt):
    k, s = welt["k"], welt["s"]
    k.annee += 1
    k.save()
    s.statut = StatutSouscription.EN_ATTENTE_PAIEMENT
    s.save()
    synchroniser_cotisation(s)
    _zahlen(s.cotisation)
    jahre = HistoriqueStatutMembre.objects.filter(membre=s.membre).values_list("annee", flat=True)
    assert list(jahre) == [k.annee]

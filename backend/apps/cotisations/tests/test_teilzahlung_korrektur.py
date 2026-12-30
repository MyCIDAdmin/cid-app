"""Teilzahlungen und Korrektur bestätigter Zahlungen (Vier-Augen-Prinzip, Rücknahme)."""

from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

import pytest
from django.core import mail
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.adhesions.models import Souscription, StatutSouscription
from apps.adhesions.services import synchroniser_cotisation
from apps.adhesions.tests.factories import CampagneAdhesionFactory, OffreAdhesionFactory
from apps.boutique.models import StatutCommande
from apps.boutique.tests.factories import CommandeFactory
from apps.cotisations.models import (
    StatutCotisation,
    Teilzahlung,
    TypeArticle,
    Zahlungsbestaetigung,
    Zahlungskorrektur,
)
from apps.cotisations.tasks import sende_mail_de_fr
from apps.cotisations.tests.factories import CotisationFactory
from apps.eintritt.models import Einlass
from apps.evenements.models import StatutInscription
from apps.evenements.tests.factories import EvenementFactory, InscriptionFactory
from apps.membres.models import StatutMembre
from apps.membres.tests.factories import MembreFactory

pytestmark = pytest.mark.django_db
HEUTE = timezone.localdate()
TEIL = "/api/v1/cotisations/teilzahlungen/"
KORREKTUR = "/api/v1/cotisations/korrekturen/"


@pytest.fixture(autouse=True)
def _ohne_schnelles_zuruecksetzen(request, monkeypatch):
    """Die meisten Tests bestätigen und beantragen mit demselben Konto und prüfen das
    Vier-Augen-Prinzip ; `schnell` lässt die 24 Stunden gelten."""
    if "schnell" not in request.fixturenames:
        monkeypatch.setattr("apps.cotisations.bestaetigungen.FRIST", timedelta(0))


@pytest.fixture
def schnell():
    return None


def _client(role, email):
    user = User.objects.create_user(email=email, password="Password123!", is_active=True, role=role)
    MembreFactory(user=user, email=email)
    c = APIClient()
    c.force_authenticate(user)
    c.user = user
    return c


@pytest.fixture
def finanz():
    return _client(Role.DIR_FINANCIER, "finanz@example.de")


@pytest.fixture
def buero():
    return _client(Role.BUREAU_ADMIN, "buero@example.de")


def _teil(c, objekt, betrag, quelle="cotisation", mode="virement_sepa"):
    return c.post(
        TEIL,
        {
            "quelle": quelle,
            "objekt": str(objekt.pk),
            "betrag": betrag,
            "datum": HEUTE.isoformat(),
            "mode_paiement": mode,
        },
        format="json",
    )


def _antrag(c, objekt, aktion="zuruecksetzen", quelle="cotisation", **mehr):
    return c.post(
        KORREKTUR,
        {
            "quelle": quelle,
            "objekt": str(objekt.pk),
            "aktion": aktion,
            "begruendung": "Überweisung wurde zurückgebucht",
            **mehr,
        },
        format="json",
    )


def _genehmigen(c, antwort):
    return c.post(f"{KORREKTUR}{antwort.data['id']}/genehmigen/")


def _mitgliedschaft(membre=None, preis="120.00"):
    kampagne = CampagneAdhesionFactory(annee=HEUTE.year)
    offre = OffreAdhesionFactory(campagne=kampagne, prix_plein=Decimal(preis))
    s = Souscription.objects.create(
        membre=membre or MembreFactory(statut=StatutMembre.EN_ATTENTE),
        campagne=kampagne,
        offre=offre,
        prix_paye=Decimal(preis),
        statut=StatutSouscription.EN_ATTENTE_PAIEMENT,
    )
    synchroniser_cotisation(s)
    s.refresh_from_db()
    return s


# --- Teilzahlung ------------------------------------------------------------------------------


def test_mitgliedschaft_gilt_erst_mit_dem_letzten_teil(finanz, django_capture_on_commit_callbacks):
    s = _mitgliedschaft()
    with (
        patch("apps.cotisations.tasks.sende_mail_de_fr.delay", side_effect=sende_mail_de_fr),
        django_capture_on_commit_callbacks(execute=True),
    ):
        assert _teil(finanz, s.cotisation, "60.00").status_code == 201
    s.refresh_from_db()
    assert s.statut == StatutSouscription.EN_ATTENTE_PAIEMENT
    s.cotisation.refresh_from_db()
    assert s.cotisation.statut == StatutCotisation.EN_ATTENTE
    zeile = finanz.get(f"/api/v1/cotisations/{s.cotisation_id}/").data
    assert zeile["teil_bezahlt"] == "60.00"
    assert any("Teilzahlung erhalten" in m.subject and "60,00" in m.body for m in mail.outbox)

    assert _teil(finanz, s.cotisation, "61.00").status_code == 400  # mehr als der Rest
    assert _teil(finanz, s.cotisation, "60.00").status_code == 201
    s.refresh_from_db()
    s.cotisation.refresh_from_db()
    assert s.cotisation.statut == StatutCotisation.PAYEE
    assert s.statut == StatutSouscription.PAYEE
    assert _teil(finanz, s.cotisation, "1.00").status_code == 400  # nicht mehr offen


def test_normale_bestaetigung_traegt_den_rest_ein(finanz):
    c = CotisationFactory(montant=Decimal("50.00"), statut=StatutCotisation.EN_ATTENTE)
    _teil(finanz, c, "20.00")
    finanz.post(f"/api/v1/cotisations/{c.pk}/marquer-payee/", {"mode_paiement": "especes"})
    betraege = Teilzahlung.objects.filter(objekt_id=c.pk).values_list("betrag", flat=True)
    assert sorted(betraege) == [Decimal("20.00"), Decimal("30.00")]


def test_teilzahlung_nur_mit_recht_und_nicht_in_der_zukunft(finanz, buero):
    c = CotisationFactory(montant=Decimal("50.00"), statut=StatutCotisation.EN_ATTENTE)
    membre = _client(Role.MEMBRE, "m@example.de")
    assert _teil(membre, c, "10.00").status_code == 403
    antwort = finanz.post(
        TEIL,
        {
            "quelle": "cotisation",
            "objekt": str(c.pk),
            "betrag": "10",
            # Zwei Tage : HEUTE entsteht beim Laden, der Lauf kann über Mitternacht gehen.
            "datum": (HEUTE + timedelta(days=2)).isoformat(),
            "mode_paiement": "especes",
        },
        format="json",
    )
    assert antwort.status_code == 400


def test_bestellung_in_teilen(finanz):
    b = CommandeFactory(statut=StatutCommande.EN_ATTENTE, montant_total=Decimal("40.00"))
    assert _teil(finanz, b, "15.00", "commande", "virement").status_code == 201
    b.refresh_from_db()
    assert b.statut == StatutCommande.EN_ATTENTE
    assert _teil(finanz, b, "25.00", "commande", "especes").status_code == 201
    b.refresh_from_db()
    assert b.statut == StatutCommande.CONFIRMEE and b.date_paiement_confirme


def test_angezahltes_verfaellt_nicht(finanz):
    from apps.boutique.tasks import verfallene_zahlungen_stornieren
    from apps.evenements.services import unbezahlte_stornieren

    gestern = timezone.now() - timedelta(days=1)
    b = CommandeFactory(
        statut=StatutCommande.EN_ATTENTE, montant_total=Decimal("40.00"), zahlung_bis=gestern
    )
    _teil(finanz, b, "10.00", "commande", "virement")
    assert verfallene_zahlungen_stornieren() == 0
    c = CotisationFactory(
        type_article=TypeArticle.EVENEMENT,
        montant=Decimal("30.00"),
        statut=StatutCotisation.EN_ATTENTE,
    )
    i = InscriptionFactory(
        evenement=EvenementFactory(),
        membre=c.membre,
        cotisation=c,
        statut=StatutInscription.EN_ATTENTE_PAIEMENT,
        zahlungsfrist_bis=gestern,
    )
    _teil(finanz, c, "10.00")
    assert unbezahlte_stornieren() == 0
    i.refresh_from_db()
    assert i.statut == StatutInscription.EN_ATTENTE_PAIEMENT


# --- Korrektur --------------------------------------------------------------------------------


def _bezahlt(finanz, s):
    finanz.post(
        f"/api/v1/cotisations/{s.cotisation_id}/marquer-payee/", {"mode_paiement": "virement_sepa"}
    )
    s.refresh_from_db()
    s.membre.refresh_from_db()
    assert s.statut == StatutSouscription.PAYEE and s.membre.statut == StatutMembre.ACTIF


def test_direkte_aenderung_einer_bezahlten_zahlung_ist_gesperrt(finanz):
    c = CotisationFactory(statut=StatutCotisation.PAYEE)
    antwort = finanz.post(
        f"/api/v1/cotisations/{c.pk}/changer-statut/", {"statut": "en_attente", "motif": "x"}
    )
    assert antwort.status_code == 400
    c.refresh_from_db()
    assert c.statut == StatutCotisation.PAYEE


def test_korrektur_wirkt_erst_nach_genehmigung_durch_eine_andere_person(finanz, buero):
    s = _mitgliedschaft()
    _bezahlt(finanz, s)
    antwort = _antrag(finanz, s.cotisation, erhalten="60.00")
    assert antwort.status_code == 201, antwort.data
    assert {f["art"] for f in antwort.data["folgen"]} == {"mitgliedschaft", "mitgliedsstatus"}
    s.refresh_from_db()
    assert s.statut == StatutSouscription.PAYEE
    assert _antrag(finanz, s.cotisation).status_code == 400  # nur ein offener Antrag
    assert _genehmigen(finanz, antwort).status_code == 403  # nicht die eigene

    assert _genehmigen(buero, antwort).status_code == 200
    s.refresh_from_db()
    s.membre.refresh_from_db()
    s.cotisation.refresh_from_db()
    assert s.cotisation.statut == StatutCotisation.EN_ATTENTE
    assert s.cotisation.reference_transaction is None and s.cotisation.date_paiement is None
    assert s.statut == StatutSouscription.EN_ATTENTE_PAIEMENT
    assert s.membre.statut == StatutMembre.EN_ATTENTE
    assert not s.membre.historique_statuts.exists()
    assert "zurückgebucht" in s.cotisation.historique_statuts.first().motif
    # 60 € waren da ; mit dem Rest ist alles wieder aktiv.
    assert _teil(finanz, s.cotisation, "60.00").status_code == 201
    s.refresh_from_db()
    s.membre.refresh_from_db()
    assert s.statut == StatutSouscription.PAYEE and s.membre.statut == StatutMembre.ACTIF
    assert _genehmigen(buero, antwort).status_code == 400  # schon entschieden


def test_auch_der_app_admin_genehmigt_nicht_die_eigene(buero):
    admin = _client(Role.SUPER_ADMIN, "admin@example.de")
    c = CotisationFactory(statut=StatutCotisation.PAYEE)
    antwort = _antrag(admin, c)
    assert _genehmigen(admin, antwort).status_code == 403
    assert buero.get(f"{KORREKTUR}?status=offen").data[0]["darf_entscheiden"] is True


def test_begruendung_pflicht_ablehnen_mit_grund_und_zurueckziehen(finanz, buero):
    c = CotisationFactory(statut=StatutCotisation.PAYEE)
    assert _antrag(finanz, c, begruendung="").status_code == 400
    antwort = _antrag(finanz, c)
    url = f"{KORREKTUR}{antwort.data['id']}/"
    assert buero.post(f"{url}ablehnen/", {}).status_code == 400
    assert buero.post(f"{url}zurueckziehen/").status_code == 403
    assert buero.post(f"{url}ablehnen/", {"grund": "Ist doch da"}).data["status"] == "abgelehnt"
    c.refresh_from_db()
    assert c.statut == StatutCotisation.PAYEE
    zweite = _antrag(finanz, c)
    assert finanz.post(f"{KORREKTUR}{zweite.data['id']}/zurueckziehen/").status_code == 200


def test_mitglied_und_rh_ohne_recht(finanz):
    c = CotisationFactory(statut=StatutCotisation.PAYEE)
    antwort = _antrag(finanz, c)
    membre = _client(Role.MEMBRE, "m@example.de")
    assert membre.get(KORREKTUR).status_code == 403
    assert _antrag(membre, c).status_code == 403
    rh = _client(Role.RH, "rh@example.de")
    assert _genehmigen(rh, antwort).status_code in (403, 404)


def test_zwischenzeitlich_geaendert_wird_nicht_ausgefuehrt(finanz, buero):
    c = CotisationFactory(statut=StatutCotisation.PAYEE)
    antwort = _antrag(finanz, c)
    c.refresh_from_db()
    c.montant += 1
    c.save()
    assert _genehmigen(buero, antwort).status_code == 400
    assert Zahlungskorrektur.objects.get().status == "offen"


def test_angaben_berichtigen_ohne_folgen(finanz, buero):
    c = CotisationFactory(
        type_article=TypeArticle.DON, montant=Decimal("50.00"), statut=StatutCotisation.PAYEE
    )
    antwort = _antrag(finanz, c, "angaben", neu_betrag="45.00", neu_mode="especes")
    assert antwort.data["folgen"] == []
    assert _genehmigen(buero, antwort).status_code == 200
    c.refresh_from_db()
    assert (c.montant, c.mode_paiement, c.statut) == (
        Decimal("45.00"),
        "especes",
        StatutCotisation.PAYEE,
    )
    s = _mitgliedschaft()
    _bezahlt(finanz, s)
    assert _antrag(finanz, s.cotisation, "angaben", neu_betrag="10.00").status_code == 400


def test_andere_zahlung_traegt_den_mitgliedsstatus_weiter(finanz, buero):
    s = _mitgliedschaft()
    _bezahlt(finanz, s)
    CotisationFactory(
        membre=s.membre,
        type_article=TypeArticle.COTISATION,
        annee=HEUTE.year,
        statut=StatutCotisation.PAYEE,
    )
    _genehmigen(buero, _antrag(finanz, s.cotisation))
    s.membre.refresh_from_db()
    assert s.membre.statut == StatutMembre.ACTIF


@pytest.mark.parametrize("genutzt", [False, True])
def test_anmeldung_wird_nur_zurueckgenommen_wenn_ungenutzt(finanz, buero, genutzt):
    c = CotisationFactory(type_article=TypeArticle.EVENEMENT, statut=StatutCotisation.PAYEE)
    i = InscriptionFactory(
        evenement=EvenementFactory(ticket_aktiv=True),
        membre=c.membre,
        cotisation=c,
        statut=StatutInscription.CONFIRMEE,
    )
    assert i.ticket.gueltig
    if genutzt:
        Einlass.objects.create(inscription=i, ticket=i.ticket, erwachsene=1)
    antwort = _antrag(finanz, c)
    assert antwort.data["folgen"][0]["zurueck"] is not genutzt
    _genehmigen(buero, antwort)
    i.refresh_from_db()
    i.ticket.refresh_from_db()
    c.refresh_from_db()
    assert c.statut == StatutCotisation.EN_ATTENTE
    assert i.ticket.gueltig is genutzt
    assert (i.statut == StatutInscription.CONFIRMEE) is genutzt


@pytest.mark.parametrize("statut", [StatutCommande.CONFIRMEE, StatutCommande.EXPEDIEE])
def test_bestellung_zuruecksetzen_und_erneut_bezahlen(finanz, buero, statut):
    b = CommandeFactory(
        statut=statut, montant_total=Decimal("40.00"), date_paiement_confirme=timezone.now()
    )
    antwort = _antrag(finanz, b, quelle="commande")
    assert _genehmigen(buero, antwort).status_code == 200
    b.refresh_from_db()
    verschickt = statut == StatutCommande.EXPEDIEE
    assert b.date_paiement_confirme is None
    assert b.statut == (statut if verschickt else StatutCommande.EN_ATTENTE)
    antwort = finanz.post(
        f"/api/v1/boutique/commandes/{b.pk}/confirmer-paiement/", {"mode_paiement": "virement"}
    )
    assert antwort.status_code == 200, antwort.data
    b.refresh_from_db()
    assert b.date_paiement_confirme and b.statut == statut


def test_alte_verschickte_bestellung_ohne_datum_gilt_nicht_als_offen(finanz):
    b = CommandeFactory(statut=StatutCommande.EXPEDIEE, montant_total=Decimal("40.00"))
    assert _teil(finanz, b, "10.00", "commande", "virement").status_code == 400


def test_teilzahlung_zuruecknehmen(finanz, buero):
    c = CotisationFactory(montant=Decimal("50.00"), statut=StatutCotisation.EN_ATTENTE)
    teil = _teil(finanz, c, "20.00").data["id"]
    antwort = _antrag(finanz, c, "teilzahlung", teilzahlung=teil)
    assert _genehmigen(buero, antwort).status_code == 200
    assert finanz.get(f"/api/v1/cotisations/{c.pk}/").data["teil_bezahlt"] == "0.00"


def test_upgrade_und_kind_kommen_zurueck_und_nach_zahlung_wieder(finanz, buero):
    from apps.adhesions import antraege
    from apps.adhesions.models import AntragStatus

    user = User.objects.create_user(email="h@example.de", password="Password123!", is_active=True)
    s = _mitgliedschaft(MembreFactory(user=user, email="h@example.de"), "50.00")
    _bezahlt(finanz, s)
    basic = s.offre
    plus = OffreAdhesionFactory(
        campagne=s.campagne, prix_plein=Decimal("80.00"), upgrade_moeglich=True
    )
    junior = OffreAdhesionFactory(
        campagne=s.campagne, prix_plein=Decimal("20.00"), fuer_weitere_personen=True
    )
    kind = {
        "art": "kind",
        "offre": str(junior.pk),
        "vorname": "Lina",
        "nachname": "M",
        "geburtsjahr": HEUTE.year - 8,
        "beziehung": "kind",
        "einwilligung": True,
    }
    antraege.upgrade_beantragen(s, plus.pk)
    antraege.personen_beantragen(s, [kind], user)
    for a in s.antraege.all():
        finanz.post(
            f"/api/v1/cotisations/{a.cotisation_id}/marquer-payee/", {"mode_paiement": "especes"}
        )
    s.refresh_from_db()
    assert s.offre == plus and s.kinder.count() == 1 and s.betrag_zu_zahlen == Decimal("100.00")

    zahlungen = [a.cotisation for a in s.antraege.all()]
    for c in zahlungen:
        assert _genehmigen(buero, _antrag(finanz, c)).status_code == 200
    s.refresh_from_db()
    assert s.offre == basic and s.kinder.count() == 0
    assert s.betrag_zu_zahlen == Decimal("50.00") and s.statut == StatutSouscription.PAYEE
    assert {a.status for a in s.antraege.all()} == {AntragStatus.ZAHLUNG_OFFEN}

    for c in zahlungen:
        assert _teil(finanz, c, str(c.montant), mode="especes").status_code == 201
    s.refresh_from_db()
    assert s.offre == plus and s.kinder.get().vorname == "Lina"
    assert s.betrag_zu_zahlen == Decimal("100.00")


def test_mitbezahlte_person_ruht_bis_zur_erneuten_zahlung(finanz, buero):
    haupt = _mitgliedschaft()
    _bezahlt(finanz, haupt)
    partner = Souscription.objects.create(
        membre=MembreFactory(),
        campagne=haupt.campagne,
        offre=haupt.offre,
        prix_paye=Decimal("10.00"),
        statut=StatutSouscription.PAYEE,
        bezahlt_ueber=haupt,
    )
    antwort = _antrag(finanz, haupt.cotisation)
    assert "familie_person" in {f["art"] for f in antwort.data["folgen"]}
    _genehmigen(buero, antwort)
    partner.refresh_from_db()
    assert partner.statut == StatutSouscription.EN_ATTENTE_PAIEMENT
    _teil(finanz, haupt.cotisation, "120.00")
    partner.refresh_from_db()
    assert partner.statut == StatutSouscription.PAYEE


# --- Eigene Bestätigung schnell zurücksetzen ----------------------------------------------------


def _bestaetigen(c, cotisation):
    return c.post(
        f"/api/v1/cotisations/{cotisation.pk}/marquer-payee/", {"mode_paiement": "especes"}
    )


@pytest.mark.usefixtures("schnell")
def test_eigene_bestaetigung_gilt_sofort_als_zurueckgesetzt(
    finanz, buero, django_capture_on_commit_callbacks
):
    s = _mitgliedschaft()
    assert _bestaetigen(finanz, s.cotisation).status_code == 200
    zeile = finanz.get(f"/api/v1/cotisations/{s.cotisation_id}/").data
    assert zeile["sofort_ruecksetzbar"] is True
    with (
        patch("apps.cotisations.tasks.sende_mail_de_fr.delay", side_effect=sende_mail_de_fr),
        django_capture_on_commit_callbacks(execute=True),
    ):
        r = _antrag(finanz, s.cotisation)
    assert r.status_code == 201 and r.data["status"] == "genehmigt" and r.data["sofort"] is True
    s.refresh_from_db()
    s.cotisation.refresh_from_db()
    assert s.cotisation.statut == StatutCotisation.EN_ATTENTE
    assert s.statut == StatutSouscription.EN_ATTENTE_PAIEMENT
    assert any("zurückgesetzt" in m.subject and m.to == [buero.user.email] for m in mail.outbox)
    assert any("aus Versehen" in m.body for m in mail.outbox)
    assert buero.user.notifications.filter(titre="Zahlung zurückgesetzt").exists()


@pytest.mark.usefixtures("schnell")
def test_andere_person_spaeter_oder_andere_aktion_braucht_genehmigung(finanz, buero):
    zweite = _client(Role.DIR_FINANCIER, "finanz2@example.de")
    s = _mitgliedschaft()
    _bestaetigen(finanz, s.cotisation)
    r = _antrag(zweite, s.cotisation)
    assert r.data["status"] == "offen" and r.data["sofort"] is False
    zweite.post(f"{KORREKTUR}{r.data['id']}/zurueckziehen/")

    r = _antrag(finanz, s.cotisation, aktion="erstattet")
    assert r.data["status"] == "offen"
    finanz.post(f"{KORREKTUR}{r.data['id']}/zurueckziehen/")

    Zahlungsbestaetigung.objects.update(am=timezone.now() - timedelta(hours=25))
    assert _antrag(finanz, s.cotisation).data["status"] == "offen"


@pytest.mark.usefixtures("schnell")
def test_bestellung_schnell_zuruecksetzen(finanz):
    c = CommandeFactory(statut=StatutCommande.EN_ATTENTE, montant_total=Decimal("45.00"))
    r = finanz.post(
        f"/api/v1/boutique/commandes/{c.pk}/confirmer-paiement/", {"mode_paiement": "virement"}
    )
    assert r.status_code == 200, r.data
    assert _antrag(finanz, c, quelle="commande").data["status"] == "genehmigt"
    c.refresh_from_db()
    assert c.date_paiement_confirme is None and c.statut == StatutCommande.EN_ATTENTE

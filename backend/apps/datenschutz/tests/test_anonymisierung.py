"""Tests — Löschantrag, Anonymisierung und gesperrtes Zahlungsarchiv."""

import json
from datetime import date
from decimal import Decimal

import pytest
from django.db.models import Sum
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import AuditLogEntry, Role, User
from apps.boutique.models import Commande
from apps.boutique.tests.factories import CommandeFactory
from apps.communaute.models import Publication
from apps.cotisations.models import Cotisation, StatutCotisation
from apps.cotisations.tests.factories import CotisationFactory
from apps.datenschutz import anonymisierung as an
from apps.datenschutz.models import Loeschvorgang
from apps.datenschutz.tasks import abschluss_mail
from apps.membres.models import Membre
from apps.membres.tests.factories import MembreFactory
from apps.notifications.email_cid import mail_de_fr
from apps.notifications.models import Notification

pytestmark = pytest.mark.django_db
API = "/api/v1/datenschutz/"


def _user(email, role=Role.MEMBRE, **kw):
    return User.objects.create_user(email=email, password="x-Pass1234", role=role, is_active=True)


@pytest.fixture
def admin():
    return _user("admin@example.de", Role.SUPER_ADMIN)


@pytest.fixture
def person():
    return MembreFactory(
        user=_user("lina.probe@example.de"),
        prenom="Lina",
        nom="Probemann",
        email="lina.probe@example.de",
        date_naissance=date(1991, 7, 23),
        date_adhesion=date(2024, 5, 17),
        adresse_de="Musterweg 7",
        code_postal_de="10115",
        ville_de="Berlin",
        cin="12345678",
        telephone="+49301234567",
    )


def _client(user):
    c = APIClient()
    c.force_authenticate(user)
    return c


def _bezahlt(person, betrag="80.00"):
    return CotisationFactory(
        membre=person,
        montant=Decimal(betrag),
        statut=StatutCotisation.PAYEE,
        date_paiement=timezone.now(),
    )


def test_person_weg_zahlen_bleiben(admin, person):
    c = _bezahlt(person)
    CommandeFactory(
        membre=person,
        statut="livree",
        nom_destinataire="Lina Probemann",
        adresse_livraison="Musterweg 7",
        date_paiement_confirme=timezone.now(),
    )
    AuditLogEntry.objects.create(action="login_success", user=person.user, ip_address="10.1.1.1")
    Publication.objects.create(auteur=person, contenu="<p>Forza!</p>")
    summe = Cotisation.objects.aggregate(s=Sum("montant"))["s"]
    nummer, user = person.numero_membre, person.user

    v = an.anonymisiere(person, user, durch=admin)

    person.refresh_from_db()
    user.refresh_from_db()
    c.refresh_from_db()
    assert str(person).endswith("Ehemaliges Mitglied")
    assert (person.telephone, person.adresse_de, person.ville_de, person.cin) == ("", "", "", None)
    assert person.date_naissance == date(1991, 1, 1) and person.date_adhesion == date(2024, 5, 1)
    assert not user.is_active and not user.has_usable_password()
    assert user.email.endswith("@geloescht.invalid") and person.email == user.email
    assert c.membre == person and Cotisation.objects.aggregate(s=Sum("montant"))["s"] == summe
    assert Publication.objects.filter(auteur=person).count() == 1
    assert AuditLogEntry.objects.get(action="login_success").ip_address is None
    assert Commande.objects.get().nom_destinataire == "Ehemaliges Mitglied"
    # Nirgends mehr auffindbar, nur verschlüsselt im Archiv.
    assert v.ergebnis["restfunde"] == {}
    archiv = json.loads(v.archiv)
    assert archiv["name"] == "Lina Probemann" and "Musterweg 7" in archiv["anschrift"]
    assert v.aufbewahren_bis == date(timezone.localdate().year + 10, 12, 31)
    # Die Nummer wird nicht neu vergeben.
    neu = MembreFactory(date_adhesion=date(2024, 6, 1))
    assert neu.numero_membre > nummer


def test_ohne_zahlung_kein_archiv(admin, person):
    v = an.anonymisiere(person, person.user, durch=admin)
    assert v.archiv == "" and v.aufbewahren_bis is None


def test_restfund_in_texten_anderer(admin, person):
    Publication.objects.create(auteur=MembreFactory(), contenu="Danke an Lina Probemann!")
    v = an.anonymisiere(person, person.user, durch=admin)
    assert v.ergebnis["restfunde"] == {"communaute.Publication": 1}


def test_hindernisse(admin, person):
    CotisationFactory(membre=person, statut=StatutCotisation.EN_ATTENTE)
    r = _client(admin).post(
        API + "anonymisieren/",
        {"membre": str(person.pk), "bestaetigung": "ANONYMISIEREN"},
        format="json",
    )
    assert r.status_code == 409 and r.json()["hindernisse"] == ["offene_zahlung"]
    assert Membre.objects.get(pk=person.pk).prenom == "Lina"
    assert set(an.hindernisse(None, admin, durch=admin)) == {"eigenes_konto", "app_admin"}


def test_api_nur_app_admin_und_mit_bestaetigung(admin, person):
    daten = {"membre": str(person.pk)}
    finanz = _user("fin@example.de", Role.DIR_FINANCIER)
    for u in (finanz, person.user):
        assert _client(u).post(API + "anonymisieren/", daten, format="json").status_code == 403
        assert _client(u).get(API + "personen/?q=lina").status_code == 403
    c = _client(admin)
    assert c.post(API + "anonymisieren/", daten, format="json").status_code == 400
    assert [p["name"] for p in c.get(API + "personen/?q=lina probe").json()] == ["Lina Probemann"]
    assert c.get(API + f"vorschau/?membre={person.pk}").json()["hindernisse"] == []
    daten["bestaetigung"] = "ANONYMISIEREN"
    assert c.post(API + "anonymisieren/", daten, format="json").status_code == 200
    assert c.get(API + "personen/?q=lina").json() == []


def test_antrag_stellen_zurueckziehen_ablehnen(admin, person, mailoutbox):
    c = _client(person.user)
    assert c.get(API + "mein/").json()["offen"] is False
    assert c.post(API + "mein/", {}, format="json").json()["offen"] is True
    c.post(API + "mein/", {}, format="json")
    assert Loeschvorgang.objects.count() == 1
    assert "Lina Probemann" in Notification.objects.get(destinataire=admin).message
    assert c.delete(API + "mein/").json()["offen"] is False
    c.post(API + "mein/", {}, format="json")
    v = Loeschvorgang.objects.get(status="beantragt")
    a = _client(admin)
    assert a.post(API + f"vorgaenge/{v.pk}/ablehnen/", {}, format="json").status_code == 400
    r = a.post(API + f"vorgaenge/{v.pk}/ablehnen/", {"grund": "Zahlung offen"}, format="json")
    assert r.json()["status"] == "abgelehnt"
    assert "Zahlung offen" in mailoutbox[0].body


def test_antrag_wird_durch_anonymisierung_erledigt(admin, person):
    from apps.aktivitaet import sperren
    from apps.aktivitaet.models import Sperre

    sperren.sperre_konto(person.user, "exporte", anzahl=10, minuten=60)
    _client(person.user).post(API + "mein/", {}, format="json")
    v = an.anonymisiere(person, person.user, durch=admin)
    assert Loeschvorgang.objects.get().status == "anonymisiert"
    assert v.ergebnis["restfunde"] == {}  # auch nicht in der Glocke der Admins
    assert not Sperre.aktive().exists()


def test_archiv_nur_mit_grund_und_protokoll(admin, person):
    _bezahlt(person)
    v = an.anonymisiere(person, person.user, durch=admin)
    finanz = _client(_user("fin@example.de", Role.DIR_FINANCIER))
    url = API + f"vorgaenge/{v.pk}/archiv/"
    assert _client(_user("m@example.de")).post(url, {"grund": "x"}).status_code == 403
    assert finanz.post(url, {}, format="json").status_code == 400
    assert finanz.post(url, {"grund": "Steuerprüfung"}).json()["name"] == "Lina Probemann"
    assert AuditLogEntry.objects.filter(action="datenschutz_archiv_geoeffnet").count() == 1
    assert len(finanz.get(API + "vorgaenge/").json()) == 1
    # Fristablauf
    assert an.archive_loeschen() == 0
    assert an.archive_loeschen(date(v.aufbewahren_bis.year + 1, 1, 1)) == 1
    assert finanz.post(url, {"grund": "x"}).status_code == 404


def test_fan_konto_ohne_mitgliedsfiche(admin):
    from apps.regionen.models import FanProfil

    user = _user("fan@example.de")
    FanProfil.objects.create(user=user, prenom="Fan", nom="Tester", datenschutz_am=timezone.now())
    v = an.anonymisiere(None, user, durch=admin)
    user.refresh_from_db()
    assert user.fan_profil.nom == "Mitglied" and v.ergebnis["restfunde"] == {}


def test_vorschlaege_nur_lange_ausgeschiedene(admin, person):
    assert an.vorschlaege() == []
    Membre.objects.filter(pk=person.pk).update(statut="inactif", date_adhesion=date(2019, 1, 1))
    assert an.vorschlaege() == [person]
    assert _client(admin).get(API + "vorschlaege/").json()[0]["name"] == "Lina Probemann"


def test_mails(mailoutbox):
    assert abschluss_mail("lina@example.de", True)
    assert "gesperrt" in mailoutbox[0].body and "bloquées" in mailoutbox[0].body
    assert not mail_de_fr("anonym-1@geloescht.invalid", ("a", []), ("b", []))

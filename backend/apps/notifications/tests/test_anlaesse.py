"""E-Mails sparen : einzelne Anlässe schalten, Voreinstellungen, Zähler."""

from datetime import timedelta

import pytest
from django.core import mail
from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.evenements.tasks import envoyer_annulation_evenement, envoyer_rappels_evenements
from apps.evenements.tests.factories import EvenementFactory, InscriptionFactory
from apps.membres.tests.factories import MembreFactory
from apps.notifications import anlaesse, push
from apps.notifications.email_cid import mail_de_fr
from apps.notifications.models import (
    Notification,
    ParametresNotification,
    PushAbo,
    PushEinstellung,
    TelegramVerknuepfung,
)
from apps.notifications.tasks import sende_geburtstagsgruesse
from apps.notifications.telegram import kategorie_von
from apps.support import mails as ticketmails
from apps.support.models import Ticket

pytestmark = pytest.mark.django_db
URL = "/api/v1/notifications/parametres/"


def konto(email, role=Role.MEMBRE, **extra):
    user = User.objects.create_user(email, "Passwort-Test-1", role=role, **extra)
    user.is_active = True
    user.save()
    return user


@pytest.fixture
def admin():
    c = APIClient()
    c.force_authenticate(konto("admin@example.de", Role.SUPER_ADMIN))
    return c


@pytest.fixture
def ticket():
    return Ticket.objects.create(user=konto("p@example.de"), betreff="Foto", name="P")


@pytest.fixture
def telegram(settings):
    settings.TELEGRAM_BOT_TOKEN = "test"

    def verbinden(user, kategorien):
        return TelegramVerknuepfung.objects.create(
            user=user, chat_id=1000 + User.objects.count() + len(user.email), kategorien=kategorien
        )

    return verbinden


def test_schalten_und_unbekanntes_ablehnen(admin):
    vorher = {a["id"]: a["modus"] for a in admin.get(URL).data["anlaesse"]}
    assert vorher["ticket_status"] == "ohne_push" and vorher["kampagne_neu"] == "immer"
    r = admin.patch(URL, {"anlaesse": {"ticket_status": "app"}}, format="json")
    assert r.status_code == 200 and not anlaesse.mail_an("ticket_status", None)
    admin.patch(URL, {"anlaesse": {"kampagne_neu": "ohne_push"}}, format="json")
    assert ParametresNotification.get_solo().mail_anlaesse == {
        "ticket_status": "app",
        "kampagne_neu": "ohne_push",
    }
    assert admin.patch(URL, {"anlaesse": {"anmeldecode": "app"}}, format="json").status_code == 400
    assert admin.patch(URL, {"anlaesse": {"abstimmung": "nie"}}, format="json").status_code == 400
    assert admin.patch(URL, {"email_boutique": False}, format="json").status_code == 200


@pytest.mark.parametrize(
    "status,mails",
    [
        ("offen", 0),
        ("in_bearbeitung", 0),
        ("wartet_auf_antwort", 0),
        ("geschlossen", 0),
        ("geloest", 1),
    ],
)
def test_zwischenschritte_mit_telegram_nur_in_der_app(ticket, telegram, status, mails):
    telegram(ticket.user, ["support"])
    ticket.status = status
    ticketmails.person_status(ticket)
    assert len(mail.outbox) == mails
    assert Notification.objects.filter(destinataire=ticket.user).count() == 1


@pytest.mark.parametrize("status", ["offen", "in_bearbeitung", "geschlossen"])
def test_zwischenschritte_ohne_push_per_mail(ticket, status):
    ticket.status = status
    ticketmails.person_status(ticket)
    assert len(mail.outbox) == 1


def test_push_regel(settings, telegram):
    """Abgewählte Art, getrennter Chat oder Server ohne Bot : dann kommt die E-Mail."""
    user = konto("x@example.de")
    assert anlaesse.mail_an("abstimmung", user)
    verknuepfung = telegram(user, [])
    assert anlaesse.mail_an("abstimmung", user)
    verknuepfung.kategorien = [kategorie_von(anlaesse.ANLAESSE["abstimmung"][2])]
    verknuepfung.save()
    assert not anlaesse.mail_an("abstimmung", user)
    assert anlaesse.mail_an("kampagne_neu", user)  # „immer“ bleibt „immer“
    settings.TELEGRAM_BOT_TOKEN = ""
    assert anlaesse.mail_an("abstimmung", user)


def test_push_geraet_zaehlt(monkeypatch):
    user = konto("x@example.de")
    typ = anlaesse.ANLAESSE["private_nachricht"][2]
    monkeypatch.setattr(push, "push_konfiguriert", lambda: True)
    PushEinstellung.objects.create(user=user, kategorien=[push.kategorie_von(typ)])
    assert anlaesse.mail_an("private_nachricht", user)  # noch kein Gerät
    PushAbo.objects.create(user=user, endpoint="https://push.example/1", p256dh="a", auth="b")
    assert not anlaesse.mail_an("private_nachricht", user)


def test_jede_art_laesst_sich_per_push_waehlen():
    """Sonst käme bei „ohne Push und Telegram“ immer eine E-Mail."""
    for anlass, (_modul, modus, typ) in anlaesse.ANLAESSE.items():
        assert modus in anlaesse.MODI and kategorie_von(typ), anlass


def test_ticket_antwort_kommt_per_mail_rueckfrage_nicht(ticket, admin, telegram):
    telegram(ticket.user, ["support"])
    telegram(User.objects.get(email="admin@example.de"), ["support"])
    ticketmails.person_eroeffnet(ticket)
    ticketmails.buero_neues_ticket(ticket, antwort=True)
    assert mail.outbox == []
    ticketmails.person_antwort(ticket)
    ticketmails.buero_neues_ticket(ticket)
    assert {m.to[0] for m in mail.outbox} == {"p@example.de", "admin@example.de"}


def test_zaehler(admin):
    cache.clear()
    assert admin.get(URL).data["mails_heute"] == 0
    mail_de_fr("a@example.de", ("T", ["x"]), ("T", ["x"]))
    mail_de_fr("anonym@example.invalid", ("T", ["x"]), ("T", ["x"]))
    assert admin.get(URL).data["mails_heute"] == 1


def test_zaehler_stoert_den_versand_nie(monkeypatch):
    def kaputt(*args, **kwargs):
        raise ConnectionError

    monkeypatch.setattr(anlaesse.cache, "add", kaputt)
    monkeypatch.setattr(anlaesse.cache, "get", kaputt)
    assert mail_de_fr("a@example.de", ("T", ["x"]), ("T", ["x"])) is True
    assert anlaesse.heute_gesendet() is None


def _angemeldet(user, tag):
    evenement = EvenementFactory(statut="publie", date_evenement=tag)
    membre = MembreFactory(user=user, statut="actif")
    InscriptionFactory(evenement=evenement, membre=membre, statut="confirmee")
    return evenement


def test_veranstaltung_erinnerung_nach_regel_absage_immer(telegram):
    """Bei mehreren Empfängern entscheidet die Regel für jede Person einzeln."""
    heute = timezone.localdate()
    mit, ohne = konto("mit@example.de"), konto("ohne@example.de")
    telegram(mit, ["veranstaltungen"])
    erste = _angemeldet(mit, heute + timedelta(days=3))
    _angemeldet(ohne, heute + timedelta(days=3))
    envoyer_rappels_evenements(heute)
    assert [m.to for m in mail.outbox] == [["ohne@example.de"]]
    assert Notification.objects.filter(destinataire__in=[mit, ohne]).count() == 2
    mail.outbox.clear()
    envoyer_annulation_evenement(str(erste.id))
    assert [m.to for m in mail.outbox] == [["mit@example.de"]]


def test_geburtstag_nur_in_der_app():
    parametres = ParametresNotification.get_solo()
    parametres.mail_anlaesse = {"geburtstag": "app"}
    parametres.save()
    heute = timezone.localdate()
    user = konto("g@example.de")
    MembreFactory(user=user, statut="actif", date_naissance=heute.replace(year=1990))
    sende_geburtstagsgruesse()
    sende_geburtstagsgruesse()
    assert mail.outbox == []
    assert Notification.objects.filter(destinataire=user).count() == 1

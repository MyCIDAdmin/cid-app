"""Tests — Zahlungserinnerungen, Hinweise von Hand, Bank- und PayPal-Daten (2026-12-28)."""

import io
from datetime import date, datetime, timedelta
from decimal import Decimal
from unittest.mock import patch

import pytest
from django.core import mail
from django.core.files.storage import FileSystemStorage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient

from apps.accounts.models import AuditLogEntry, Role, User
from apps.boutique.tests.factories import CommandeFactory
from apps.communaute.tests.factories import TippspielFactory, TippspielTeilnahmeFactory
from apps.cotisations import gateways
from apps.cotisations.models import (
    Cotisation,
    ErinnerungsRegel,
    MailStatus,
    StatutCotisation,
    Zahlungshinweis,
    Zahlungsverbindung,
)
from apps.cotisations.tests.factories import CotisationFactory
from apps.cotisations.zahlungshinweise import sende_faellige_erinnerungen
from apps.cotisations.zahlungsverbindung import iban_gueltig, paypal_zugang
from apps.evenements.tests.factories import EvenementFactory, InscriptionFactory
from apps.membres.tests.factories import MembreFactory
from apps.notifications.models import Notification

pytestmark = pytest.mark.django_db

HINWEISE = "/api/v1/cotisations/zahlungshinweise/"
REGELN = "/api/v1/cotisations/erinnerungsregeln/"
VERBINDUNG = "/api/v1/cotisations/zahlungsverbindung/"
START = date(2027, 3, 1)


@pytest.fixture(autouse=True)
def _celery_sofort(django_capture_on_commit_callbacks):
    """Aufgaben laufen direkt, damit die Mail im Test ankommt."""
    from apps.cotisations.tasks import sende_zahlungshinweis_mail

    with (
        patch.object(sende_zahlungshinweis_mail, "delay", side_effect=sende_zahlungshinweis_mail),
        patch("django.db.transaction.on_commit", side_effect=lambda f, *a, **k: f()),
    ):
        yield


def _konto(rolle, email):
    user = User.objects.create_user(
        email=email, password="Password123!", role=rolle, is_active=True
    )
    MembreFactory(user=user)
    client = APIClient()
    client.force_authenticate(user=user)
    return user, client


def _offen(art="don", am=START, **kw):
    user = kw.pop("user", None) or User.objects.create_user(
        email=f"m{Cotisation.objects.count()}@example.de", password="Password123!"
    )
    c = CotisationFactory(
        membre=MembreFactory(user=user),
        type_article=art,
        statut=StatutCotisation.EN_ATTENTE,
        libelle="Testzahlung",
        montant=Decimal("12.50"),
        **kw,
    )
    zeit = timezone.make_aware(datetime(am.year, am.month, am.day, 12))
    Cotisation.objects.filter(pk=c.pk).update(created_at=zeit)
    return c


def _regel(art="don", **kw):
    werte = {"aktiv": True, "faellig_tage": 10, "tage_vor": [3], "tage_nach": [1, 7], **kw}
    return ErinnerungsRegel.objects.update_or_create(art=art, defaults=werte)[0]


# --- Automatische Erinnerungen -----------------------------------------------------------------


def test_alle_arten_haben_eine_regel_und_sind_anfangs_aus():
    assert ErinnerungsRegel.objects.count() == 8
    assert not ErinnerungsRegel.objects.filter(aktiv=True).exists()
    _offen()
    assert sende_faellige_erinnerungen(START + timedelta(days=15)) == {}


def test_erinnerung_vor_und_nach_faelligkeit_je_einmal():
    c = _offen()
    _regel()
    # fällig am 11.03. ; erwartet : 08.03. (3 davor), 12.03. (1 danach), 18.03. (7 danach)
    versandtage = []
    for n in range(30):
        tag = START + timedelta(days=n)
        if sende_faellige_erinnerungen(tag)["don"]:
            versandtage.append(tag)
    assert versandtage == [date(2027, 3, 8), date(2027, 3, 12), date(2027, 3, 18)]
    assert list(
        Zahlungshinweis.objects.filter(objekt_id=c.id)
        .order_by("tage_offset")
        .values_list("tage_offset", flat=True)
    ) == [-3, 1, 7]
    assert len(mail.outbox) == 3
    assert "Testzahlung" in mail.outbox[0].subject
    assert f"CID-{c.id.hex[:8].upper()}" in mail.outbox[0].body
    assert "DE38 1009 0000 2891 4900 06" in mail.outbox[0].body
    assert Notification.objects.filter(type_notification="zahlungshinweis").count() == 3


def test_ausgefallener_lauf_wird_nachgeholt_alte_zahlungen_nicht():
    _offen()
    _regel(tage_vor=[], tage_nach=[1])
    assert sende_faellige_erinnerungen(date(2027, 3, 14))["don"] == 1
    Zahlungshinweis.objects.all().delete()
    assert sende_faellige_erinnerungen(date(2027, 3, 15))["don"] == 0


def test_bezahlte_zahlung_wird_nicht_erinnert():
    c = _offen()
    _regel()
    Cotisation.objects.filter(pk=c.pk).update(statut=StatutCotisation.PAYEE)
    assert sende_faellige_erinnerungen(date(2027, 3, 12))["don"] == 0


def test_erinnerung_vor_dem_auftrag_entfaellt():
    _offen()
    _regel(faellig_tage=2, tage_vor=[5], tage_nach=[])
    assert all(sende_faellige_erinnerungen(START + timedelta(days=n))["don"] == 0 for n in range(5))


def test_veranstaltung_nutzt_eigene_frist_und_laesst_stornofrist_aus():
    c = _offen("evenement")
    anmeldung = InscriptionFactory(
        evenement=EvenementFactory(date_limite_paiement=date(2027, 4, 1)),
        membre=c.membre,
        cotisation=c,
    )
    _regel("evenement", tage_vor=[2], tage_nach=[])
    assert sende_faellige_erinnerungen(date(2027, 3, 8))["evenement"] == 0
    assert sende_faellige_erinnerungen(date(2027, 3, 30))["evenement"] == 1
    Zahlungshinweis.objects.all().delete()
    anmeldung.zahlungsfrist_bis = timezone.now()
    anmeldung.save()
    assert sende_faellige_erinnerungen(date(2027, 3, 30))["evenement"] == 0


def test_shop_und_tippspiel_werden_erinnert():
    heute = timezone.localdate()
    CommandeFactory(montant_total=Decimal("30.00"))
    TippspielTeilnahmeFactory(
        tippspiel=TippspielFactory(montant_participation=Decimal("5.00")),
        statut_paiement="en_attente",
    )
    for art in ("boutique", "tippspiel"):
        _regel(art, faellig_tage=1, tage_vor=[], tage_nach=[1])
    assert sende_faellige_erinnerungen(heute + timedelta(days=2)) == {"boutique": 1, "tippspiel": 1}


def test_bei_abgeschalteten_mails_kommt_nur_die_glocke():
    _offen()
    _regel()
    with patch("apps.cotisations.zahlungshinweise.email_module_actif", return_value=False):
        assert sende_faellige_erinnerungen(date(2027, 3, 12))["don"] == 1
    assert not mail.outbox
    assert Zahlungshinweis.objects.get().mail_status == MailStatus.AUS


def test_fehlgeschlagene_mail_steht_im_protokoll():
    _offen()
    _regel()
    with patch("apps.cotisations.zahlungshinweise.envoyer_email_cid", return_value=0):
        sende_faellige_erinnerungen(date(2027, 3, 12))
    assert Zahlungshinweis.objects.get().mail_status == MailStatus.FEHLER


# --- Regeln über die API -----------------------------------------------------------------------


def test_regel_aendern_sortiert_und_prueft():
    _user, dg = _konto(Role.DIR_FINANCIER, "dg@example.de")
    r = dg.patch(
        f"{REGELN}don/",
        {"aktiv": True, "faellig_tage": 5, "tage_vor": [1, 7, 1], "tage_nach": [9, 2]},
        format="json",
    )
    assert r.status_code == 200
    assert (r.data["tage_vor"], r.data["tage_nach"]) == ([7, 1], [2, 9])
    leer = dg.patch(f"{REGELN}don/", {"tage_vor": [], "tage_nach": []}, format="json")
    assert leer.status_code == 400
    assert dg.patch(f"{REGELN}don/", {"tage_nach": [0]}, format="json").status_code == 400


def test_mitglied_sieht_keine_regeln():
    _user, m = _konto(Role.MEMBRE, "m@example.de")
    assert m.get(REGELN).status_code == 403


# --- Hinweise von Hand -------------------------------------------------------------------------


def test_hinweis_von_hand_mit_nachricht_und_sperre():
    _user, dg = _konto(Role.DIR_FINANCIER, "dg@example.de")
    c = _offen()
    bezahlt = CotisationFactory(statut=StatutCotisation.PAYEE)
    daten = {
        "quelle": "cotisation",
        "objekte": [str(c.id), str(bezahlt.id)],
        "nachricht": "Bitte bis Freitag.",
    }
    r = dg.post(HINWEISE, daten, format="json")
    assert r.status_code == 200
    assert r.data["ergebnis"] == {str(c.id): "gesendet", str(bezahlt.id): "nicht_offen"}
    assert len(mail.outbox) == 1 and "Bitte bis Freitag." in mail.outbox[0].body
    n = Notification.objects.get(type_notification="zahlungshinweis")
    assert n.destinataire == c.membre.user and n.lien == f"/cotisation?paiement={c.id}"

    nochmal = dg.post(HINWEISE, daten, format="json")
    assert nochmal.data["ergebnis"][str(c.id)] == "gesperrt"
    assert len(mail.outbox) == 1

    liste = dg.get(HINWEISE, {"quelle": "cotisation", "objekte": str(c.id)})
    assert [h["mail_status"] for h in liste.data] == ["gesendet"]


def test_hinweis_ohne_kontaktweg():
    _user, dg = _konto(Role.DIR_FINANCIER, "dg@example.de")
    c = CotisationFactory(
        statut=StatutCotisation.EN_ATTENTE, membre=MembreFactory(user=None, email="")
    )
    r = dg.post(HINWEISE, {"quelle": "cotisation", "objekte": [str(c.id)]}, format="json")
    assert r.data["ergebnis"][str(c.id)] == "kein_kontakt"


def test_hinweis_fuer_shop_bestellung():
    _user, dg = _konto(Role.DIR_FINANCIER, "dg@example.de")
    b = CommandeFactory(montant_total=Decimal("30.00"))
    r = dg.post(HINWEISE, {"quelle": "commande", "objekte": [str(b.id)]}, format="json")
    assert r.data["ergebnis"][str(b.id)] == "gesendet"


@pytest.mark.parametrize("quelle", ["cotisation", "commande", "tippspiel"])
@pytest.mark.parametrize("rolle", [Role.MEMBRE, Role.RH])
def test_hinweis_nur_mit_recht(quelle, rolle):
    _user, client = _konto(rolle, "x@example.de")
    c = _offen()
    daten = {"quelle": quelle, "objekte": [str(c.id)]}
    assert client.post(HINWEISE, daten, format="json").status_code == 403
    assert client.get(HINWEISE, daten | {"objekte": str(c.id)}).status_code == 403


# --- Bank- und PayPal-Daten --------------------------------------------------------------------


def test_iban_pruefung():
    assert iban_gueltig("DE38100900002891490006")
    assert not iban_gueltig("DE3810090002891490006")  # die frühere, zu kurze IBAN der App
    assert not iban_gueltig("DE38100900002891490007")
    assert iban_gueltig("FR1420041010050500013M02606")


def test_nur_app_admin_aendert_finanzdirektor_liest():
    _u, dg = _konto(Role.DIR_FINANCIER, "dg@example.de")
    _u, bureau = _konto(Role.BUREAU_ADMIN, "b@example.de")
    assert dg.get(VERBINDUNG).status_code == 200
    assert dg.patch(VERBINDUNG, {"bank": "X"}, format="json").status_code == 403
    assert dg.post(f"{VERBINDUNG}paypal-testen/").status_code == 403
    assert bureau.get(VERBINDUNG).status_code == 403


def test_aendern_protokolliert_und_meldet_ohne_secret_preiszugeben():
    user, admin = _konto(Role.SUPER_ADMIN, "a@example.de")
    dg, _client = _konto(Role.DIR_FINANCIER, "dg@example.de")
    r = admin.patch(
        VERBINDUNG,
        {
            "iban": "de38 1009 0000 2891 4900 06",
            "bank": "Berliner Volksbank",
            "paypal_client_id": "kennung",
            "paypal_client_secret": "streng-geheim",
        },
        format="json",
    )
    assert r.status_code == 200
    assert "streng-geheim" not in str(r.data) and "paypal_client_secret" not in r.data
    assert r.data["paypal_secret_gesetzt"] is True and r.data["paypal_quelle"] == "app"
    with connection.cursor() as cursor:
        cursor.execute("SELECT paypal_client_secret FROM cotisations_zahlungsverbindung")
        assert "streng-geheim" not in cursor.fetchone()[0]
    eintrag = AuditLogEntry.objects.get(action="zahlungsverbindung_geaendert")
    assert eintrag.metadata["felder"] == ["bank", "paypal_client_id", "paypal_client_secret"]
    empfaenger = Notification.objects.filter(type_notification="zahlungsverbindung")
    assert {n.destinataire for n in empfaenger} == {user, dg}

    # Leeres Secret lässt das alte stehen ; ohne Änderung keine neue Meldung.
    admin.patch(VERBINDUNG, {"paypal_client_secret": ""}, format="json")
    assert Zahlungsverbindung.get_solo().paypal_client_secret == "streng-geheim"
    assert empfaenger.count() == 2
    admin.patch(VERBINDUNG, {"paypal_secret_loeschen": True}, format="json")
    assert Zahlungsverbindung.get_solo().paypal_client_secret == ""


def test_falsche_iban_wird_abgelehnt():
    _u, admin = _konto(Role.SUPER_ADMIN, "a@example.de")
    r = admin.patch(VERBINDUNG, {"iban": "DE38 1009 000 2891 4900 06"}, format="json")
    assert r.status_code == 400 and "iban" in r.data["details"]


def test_mitglied_bekommt_nur_die_zahlungsdaten():
    _u, m = _konto(Role.MEMBRE, "m@example.de")
    r = m.get("/api/v1/cotisations/zahlungsdaten/")
    assert r.data["iban"] == "DE38 1009 0000 2891 4900 06"
    assert not [k for k in r.data if "client" in k or "webhook" in k or "modus" in k]
    assert APIClient().get("/api/v1/cotisations/zahlungsdaten/").status_code == 401


def test_app_daten_haben_vorrang_vor_dem_server(settings):
    settings.PAYPAL_CLIENT_ID, settings.PAYPAL_CLIENT_SECRET = "server", "s"
    settings.PAYPAL_MODE = "sandbox"
    assert paypal_zugang().quelle == "server"
    v = Zahlungsverbindung.get_solo()
    v.paypal_client_id, v.paypal_client_secret, v.paypal_modus = "app", "geheim", "live"
    v.save()
    assert (paypal_zugang().quelle, paypal_zugang().client_id) == ("app", "app")
    assert gateways._paypal_base_url() == "https://api-m.paypal.com"


def test_paypal_testen_meldet_ergebnis():
    _u, admin = _konto(Role.SUPER_ADMIN, "a@example.de")
    url = f"{VERBINDUNG}paypal-testen/"
    assert admin.post(url).data["ok"] is False
    with patch("apps.cotisations.zahlungshinweis_views.teste_paypal_zugang"):
        assert admin.post(url).data["ok"] is True


# --- QR-Bilder ---------------------------------------------------------------------------------


@pytest.fixture
def _lokaler_speicher(tmp_path):
    felder = [Zahlungsverbindung._meta.get_field(f) for f in ("qr_bank", "qr_paypal")]
    vorher = [f.storage for f in felder]
    for f in felder:
        f.storage = FileSystemStorage(location=str(tmp_path), base_url="/media-test/")
    yield tmp_path
    for f, speicher in zip(felder, vorher):
        f.storage = speicher


def _png(name="qr.png"):
    puffer = io.BytesIO()
    Image.new("RGB", (60, 60), "white").save(puffer, "PNG")
    return SimpleUploadedFile(name, puffer.getvalue(), "image/png")


def _dateien(pfad):
    return [p for p in pfad.rglob("*") if p.is_file()]


def test_qr_bild_hochladen_ersetzen_anzeigen_entfernen(_lokaler_speicher):
    _u, admin = _konto(Role.SUPER_ADMIN, "a@example.de")
    _u, m = _konto(Role.MEMBRE, "m@example.de")
    url = f"{VERBINDUNG}qr/bank/"
    r = admin.post(url, {"bild": _png()}, format="multipart")
    assert r.status_code == 200 and r.data["qr_bank_url"] and not r.data["qr_paypal_url"]
    daten = m.get("/api/v1/cotisations/zahlungsdaten/").data
    assert daten["qr_bank_url"] == r.data["qr_bank_url"] and daten["qr_paypal_url"] == ""
    admin.post(url, {"bild": _png()}, format="multipart")
    assert len(_dateien(_lokaler_speicher)) == 1
    assert admin.delete(url).data["qr_bank_url"] == ""
    assert not _dateien(_lokaler_speicher)
    eintraege = AuditLogEntry.objects.filter(action="zahlungsverbindung_geaendert")
    assert eintraege.count() == 3
    assert eintraege.first().metadata["felder"] == ["qr_bank"]


def test_neue_iban_entfernt_nur_das_bank_bild(_lokaler_speicher):
    _u, admin = _konto(Role.SUPER_ADMIN, "a@example.de")
    for art in ("bank", "paypal"):
        admin.post(f"{VERBINDUNG}qr/{art}/", {"bild": _png()}, format="multipart")
    unveraendert = admin.patch(VERBINDUNG, {"bank": "Neu"}, format="json")
    assert unveraendert.data["qr_bank_url"]
    r = admin.patch(VERBINDUNG, {"iban": "DE89370400440532013000"}, format="json")
    assert r.data["qr_bank_url"] == "" and r.data["qr_paypal_url"]
    assert len(_dateien(_lokaler_speicher)) == 1


def test_qr_bild_nur_app_admin_und_nur_bilder(_lokaler_speicher):
    _u, dg = _konto(Role.DIR_FINANCIER, "dg@example.de")
    _u, admin = _konto(Role.SUPER_ADMIN, "a@example.de")
    url = f"{VERBINDUNG}qr/paypal/"
    assert dg.post(url, {"bild": _png()}, format="multipart").status_code == 403
    assert dg.delete(url).status_code == 403
    svg = SimpleUploadedFile("qr.png", b"<svg onload='alert(1)'/>", "image/png")
    assert admin.post(url, {"bild": svg}, format="multipart").status_code == 400
    falsch = admin.post(f"{VERBINDUNG}qr/iban/", {"bild": _png()}, format="multipart")
    assert falsch.status_code == 404
    assert not _dateien(_lokaler_speicher)

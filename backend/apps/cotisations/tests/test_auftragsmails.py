"""Tests — Auftragsbestätigung und Beleg per E-Mail (apps.cotisations.auftragsmails)."""

from decimal import Decimal
from unittest.mock import patch

import pytest
from django.test import TestCase

from apps.accounts.models import User
from apps.boutique.tasks import envoyer_email_commande_confirmee, sende_zahlungsbeleg_commande
from apps.boutique.tests.factories import CommandeFactory
from apps.cotisations import auftragsmails
from apps.cotisations.models import Cotisation, ModePaiement, StatutCotisation, TypeArticle
from apps.cotisations.notifications import notifier_paiement_confirme
from apps.cotisations.zahlungshinweise import referenz_fuer
from apps.membres.tests.factories import MembreFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def membre():
    user = User.objects.create_user(
        email="amal@example.de", password="Password123!", is_active=True
    )
    return MembreFactory(user=user, prenom="Amal")


def _zahlung(membre, **extra):
    werte = {
        "membre": membre,
        "type_article": TypeArticle.DON,
        "libelle": "Don libre à l'association",
        "montant": Decimal("25.00"),
        "statut": StatutCotisation.EN_ATTENTE,
        **extra,
    }
    return Cotisation.objects.create(**werte)


def test_bestaetigung_nennt_betrag_konto_und_verwendungszweck(membre, mailoutbox):
    c = _zahlung(membre)
    assert auftragsmails.sende_auftragsbestaetigung(str(c.pk)) == "gesendet"
    mail = mailoutbox[0]
    assert mail.to == ["amal@example.de"]
    assert mail.subject == (
        "Danke für deinen Auftrag: Spende an den Verein · Merci pour votre commande"
    )
    for text in (referenz_fuer(c), "25,00 €", "DE38 1009 0000 2891 4900 06", "Don libre", "Amal"):
        assert text in mail.body
    # Derselbe Stand geht nie zweimal hinaus.
    assert auftragsmails.sende_auftragsbestaetigung(str(c.pk)) == "schon_gesendet"
    assert len(mailoutbox) == 1


def test_geaenderter_auftrag_wird_neu_bestaetigt(membre, mailoutbox):
    c = _zahlung(membre)
    auftragsmails.sende_auftragsbestaetigung(str(c.pk))
    Cotisation.objects.filter(pk=c.pk).update(montant=Decimal("45.00"))
    auftragsmails.sende_auftragsbestaetigung(str(c.pk))
    assert mailoutbox[1].subject.startswith("Dein Auftrag wurde geändert")
    assert "45,00 €" in mailoutbox[1].body


@pytest.mark.parametrize("statut", [StatutCotisation.PAYEE, StatutCotisation.ANNULEE])
def test_bezahlt_oder_storniert_keine_bestaetigung(membre, mailoutbox, statut):
    c = _zahlung(membre, statut=statut, mode_paiement=ModePaiement.ESPECES)
    assert auftragsmails.sende_auftragsbestaetigung(str(c.pk)) == "nicht_offen"
    assert not mailoutbox


def test_nach_fehlgeschlagenem_versand_ist_ein_neuer_versuch_moeglich(membre, mailoutbox):
    c = _zahlung(membre)
    with patch.object(auftragsmails, "envoyer_email_cid", return_value=0):
        assert auftragsmails.sende_auftragsbestaetigung(str(c.pk)) == "fehler"
    assert auftragsmails.sende_auftragsbestaetigung(str(c.pk)) == "gesendet"


def test_beleg_folgt_nach_der_zahlung(membre, mailoutbox):
    c = _zahlung(membre, statut=StatutCotisation.PAYEE, mode_paiement=ModePaiement.ESPECES)
    with patch("apps.cotisations.tasks.sende_zahlungsbeleg_task.delay") as delay:
        with TestCase.captureOnCommitCallbacks(execute=True):
            notifier_paiement_confirme(c)
    delay.assert_called_once_with(str(c.pk))

    assert auftragsmails.sende_zahlungsbeleg(str(c.pk)) == "gesendet"
    mail = mailoutbox[-1]
    assert mail.subject == "Zahlung bestätigt: Spende an den Verein · Paiement confirmé"
    (name, inhalt, typ) = mail.attachments[0]
    assert name == f"Zahlungsbeleg-{c.reference_transaction}.pdf"
    assert typ == "application/pdf" and inhalt.startswith(b"%PDF")


def test_ohne_beleg_kommt_die_bestaetigung_trotzdem(membre, mailoutbox):
    c = _zahlung(membre, statut=StatutCotisation.PAYEE, mode_paiement=ModePaiement.PAYPAL)
    with patch("apps.cotisations.pdf.generate_receipt_pdf", side_effect=OSError):
        assert auftragsmails.sende_zahlungsbeleg(str(c.pk)) == "gesendet"
    assert mailoutbox[-1].attachments == []
    assert "Anhang" not in mailoutbox[-1].body


def test_spende_ueber_die_app_loest_die_bestaetigung_aus(membre, client):
    from django.urls import reverse
    from rest_framework.test import APIClient

    api = APIClient()
    api.force_authenticate(user=membre.user)
    with patch("apps.cotisations.tasks.sende_auftragsbestaetigung_task.apply_async") as apply_async:
        with TestCase.captureOnCommitCallbacks(execute=True):
            r = api.post(
                reverse("cotisations:cotisation-list"),
                {
                    "type_article": "don",
                    "libelle": "Don libre à l'association",
                    "montant": "25.00",
                    "mode_paiement": "virement_sepa",
                },
                format="json",
            )
    assert r.status_code == 201, r.data
    apply_async.assert_called_once_with(args=[r.data["id"]], countdown=auftragsmails.VERZOEGERUNG)


def test_shop_bestaetigung_mit_kontodaten_und_rechnung_nach_zahlung(membre, mailoutbox):
    from django.utils import timezone

    b = CommandeFactory(membre=membre, montant_total=Decimal("45.00"))
    envoyer_email_commande_confirmee(str(b.id))
    assert b.numero_commande in mailoutbox[0].subject
    assert "DE38 1009 0000 2891 4900 06" in mailoutbox[0].body
    assert f"Verwendungszweck: {b.numero_commande}" in mailoutbox[0].body
    assert mailoutbox[0].attachments == []

    sende_zahlungsbeleg_commande(str(b.id))
    assert len(mailoutbox) == 1  # noch nicht bezahlt
    b.date_paiement_confirme = timezone.now()
    b.save()
    sende_zahlungsbeleg_commande(str(b.id))
    assert mailoutbox[1].attachments[0][0] == f"Rechnung-{b.numero_commande}.pdf"


def test_anmeldung_mit_rabatt_verspricht_die_zahlungsdaten_erst_nach_der_pruefung(
    membre, mailoutbox
):
    from apps.adhesions.models import StatutSouscription
    from apps.adhesions.tasks import sende_nachweis_fehlt
    from apps.adhesions.tests.factories import SouscriptionFactory

    s = SouscriptionFactory(membre=membre, statut=StatutSouscription.EN_ATTENTE_JUSTIFICATIF)
    sende_nachweis_fehlt(str(s.pk))
    assert "Nachweis" in mailoutbox[0].body
    assert "DE38" not in mailoutbox[0].body

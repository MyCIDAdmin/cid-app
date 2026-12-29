"""Jede E-Mail der App ist zweisprachig (DE und FR) und läuft über das gemeinsame Layout."""

import re
from pathlib import Path

import pytest

from apps.notifications.email_cid import Texte, envoyer_email_cid, mail_de_fr

pytestmark = pytest.mark.django_db
APPS = Path(__file__).resolve().parents[2]


def test_kein_versand_am_layout_vorbei():
    treffer = [
        str(p.relative_to(APPS))
        for p in APPS.rglob("*.py")
        if "tests" not in p.parts
        and p.name != "email_cid.py"
        and re.search(
            r"^from django\.core\.mail import|^import django\.core\.mail", p.read_text(), re.M
        )
    ]
    assert treffer == []


def test_mail_de_fr_enthaelt_beide_sprachen(mailoutbox):
    assert mail_de_fr("a@example.de", ("Hallo", ["Text"]), ("Bonjour", ["Texte"]), lien="/x")
    m = mailoutbox[0]
    assert m.subject == "Hallo · Bonjour"
    for wort in ("Hallo", "Bonjour", "In der App öffnen", "Ouvrir dans l'application"):
        assert wort in m.body


def test_arabisch_wird_nicht_versendet_und_betreff_ergaenzt(mailoutbox):
    envoyer_email_cid(
        sujet="Zahlung bestätigt: Spende",
        destinataire="a@example.de",
        textes={"de": Texte("Zahlung"), "fr": Texte("Paiement confirmé"), "ar": Texte("مرحبا")},
        lien="https://my-cid.de/kalender",
    )
    m = mailoutbox[0]
    assert m.subject == "Zahlung bestätigt: Spende · Paiement confirmé"
    assert "مرحبا" not in m.body + m.alternatives[0][0]
    assert 'href="https://my-cid.dehttps' not in m.alternatives[0][0]

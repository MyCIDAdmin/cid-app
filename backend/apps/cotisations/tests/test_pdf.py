"""
Tests unitaires — génération du reçu PDF (AHM-17, RICEFW R-010).

Le PDF binaire lui-même n'est pas parsé (WeasyPrint compresse les flux de texte) : on vérifie
la signature %PDF- et, séparément, la langue (toujours allemande) transmise au
gabarit — plus robuste qu'une recherche de sous-chaîne dans les octets du PDF.
"""

import pytest

from apps.accounts.models import Role, User
from apps.cotisations import pdf as pdf_modul
from apps.cotisations.pdf import TRADUCTIONS, generate_receipt_pdf
from apps.cotisations.tests.factories import CotisationFactory
from apps.membres.tests.factories import MembreFactory

pytestmark = pytest.mark.django_db


def _user(langue_preferee):
    return User.objects.create_user(
        email=f"{langue_preferee}@example.de",
        password="Password123!",
        role=Role.MEMBRE,
        is_active=True,
        langue_preferee=langue_preferee,
    )


def test_generate_receipt_pdf_retourne_un_pdf_valide():
    cotisation = CotisationFactory()

    pdf_bytes = generate_receipt_pdf(cotisation)

    assert isinstance(pdf_bytes, bytes)
    assert pdf_bytes.startswith(b"%PDF-")
    assert len(pdf_bytes) > 1000  # un PDF WeasyPrint valide n'est jamais quasi-vide


def test_beleg_immer_deutsch(monkeypatch):
    """Belege kommen auf Deutsch, auch wenn das Konto auf Französisch steht (29.12.2026)."""
    gesehen = {}
    monkeypatch.setattr(
        pdf_modul, "render_to_string", lambda _v, k: gesehen.update(k) or "<html></html>"
    )
    membre = MembreFactory(user=_user("fr"))
    generate_receipt_pdf(CotisationFactory(membre=membre))
    assert gesehen["langue"] == "de"


def test_toutes_les_traductions_ont_les_memes_cles():
    cles_fr = set(TRADUCTIONS["fr"].keys())
    cles_de = set(TRADUCTIONS["de"].keys())
    assert cles_fr == cles_de


def test_pdf_genere_en_allemand_pour_un_membre_de():
    user_de = _user("de")
    membre = MembreFactory(user=user_de)
    cotisation = CotisationFactory(membre=membre)

    pdf_bytes = generate_receipt_pdf(cotisation)

    assert pdf_bytes.startswith(b"%PDF-")

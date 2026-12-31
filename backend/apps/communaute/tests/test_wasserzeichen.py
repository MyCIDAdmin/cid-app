"""CID-Zeichen in Album- und Neuigkeiten-Fotos."""

import io
import uuid

import pytest
from django.core.files.base import ContentFile
from PIL import Image, ImageChops

from apps.communaute import wasserzeichen
from apps.communaute.models import Photo
from apps.communaute.tests.factories import PhotoFactory
from apps.communaute.validators import valider_et_reencoder_photo


def _datei(format="JPEG", groesse=(800, 600), modus="RGB"):
    puffer = io.BytesIO()
    Image.new(modus, groesse, "steelblue").save(puffer, format=format)
    return ContentFile(puffer.getvalue(), name="x")


@pytest.mark.parametrize("format", ["JPEG", "PNG", "WEBP"])
def test_zeichen_sitzt_unten_rechts(format):
    ohne = Image.open(valider_et_reencoder_photo(_datei(format))).convert("RGB")
    datei = valider_et_reencoder_photo(_datei(format), zeichen=True)
    mit = Image.open(datei).convert("RGB")
    assert datei.name.startswith("cid-") and mit.size == (800, 600)
    unterschied = ImageChops.difference(ohne, mit).point(lambda v: 255 if v > 40 else 0)
    links, oben, _, _ = unterschied.getbbox()
    assert links > 400 and oben > 300


@pytest.mark.parametrize("groesse", [(60, 40), (300, 2000), (2000, 200)])
def test_auch_ungewoehnliche_formate(groesse):
    assert wasserzeichen.markieren(Image.new("RGB", groesse)).size == groesse


def test_durchsichtigkeit_bleibt():
    assert wasserzeichen.markieren(Image.new("RGBA", (400, 300), (0, 0, 0, 0))).mode == "RGBA"


@pytest.mark.django_db
def test_vorhandene_bilder_werden_ersetzt_und_nur_einmal(monkeypatch):
    ordner = f"albums/{uuid.uuid4()}/{uuid.uuid4()}"
    dateien = {f"{ordner}/alt.jpg": _datei().read(), f"{ordner}/kaputt.jpg": b"kein Bild"}
    speicher = Photo._meta.get_field("image").storage
    monkeypatch.setattr(speicher, "open", lambda n, m="rb": io.BytesIO(dateien[n]))
    monkeypatch.setattr(speicher, "delete", dateien.pop)
    monkeypatch.setattr(
        speicher, "save", lambda n, inhalt, **kw: dateien.update({n: inhalt.read()}) or n
    )
    fotos = [PhotoFactory(), PhotoFactory()]
    for foto, name in zip(fotos, list(dateien)):
        Photo.objects.filter(pk=foto.pk).update(image=name)

    assert wasserzeichen.alte_bilder_markieren() == 1
    fotos[0].refresh_from_db()
    fotos[1].refresh_from_db()
    assert fotos[0].image.name.startswith(f"{ordner}/cid-") and fotos[0].image.name in dateien
    assert len(fotos[0].image.name) <= 100
    assert f"{ordner}/alt.jpg" not in dateien
    assert fotos[1].image.name == f"{ordner}/kaputt.jpg" and fotos[1].image.name in dateien
    assert wasserzeichen.alte_bilder_markieren() == 0


def test_gekuerzter_dateiname_behaelt_die_markierung(monkeypatch):
    speicher = Photo._meta.get_field("image").storage
    monkeypatch.setattr(speicher, "exists", lambda name: False)
    datei = valider_et_reencoder_photo(_datei(), zeichen=True)
    name = f"albums/{uuid.uuid4()}/{uuid.uuid4()}/{datei.name}"
    kurz = speicher.get_available_name(name, max_length=100)
    assert len(kurz) <= 100 and "/cid-" in kurz

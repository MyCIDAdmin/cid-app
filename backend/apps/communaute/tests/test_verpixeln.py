"""Gesichter in Fotos unkenntlich machen."""

import io

import pytest
from django.core.files.base import ContentFile
from PIL import Image, ImageChops
from rest_framework.exceptions import ValidationError
from rest_framework.test import APIClient

from apps.accounts.models import Role
from apps.communaute import verpixeln as v
from apps.communaute.models import Photo, Publication
from apps.communaute.tests.factories import PhotoFactory, PublicationFactory
from apps.communaute.tests.test_api import _user_avec_membre

BEREICH = {"x": 0.1, "y": 0.1, "b": 0.3, "h": 0.3}


def _muster(groesse=(400, 300)):
    """Feines Muster : jede Mittelung fällt auf."""
    bild = Image.new("RGB", groesse)
    bild.putdata(
        [((x * 37) % 256, (y * 53) % 256, (x * y) % 256) for y in range(300) for x in range(400)]
    )
    return bild


def test_nur_der_bereich_wird_verpixelt():
    vorher = _muster()
    nachher = v.verpixeln(vorher, [(0.1, 0.1, 0.3, 0.3)])
    links, oben, rechts, unten = ImageChops.difference(vorher, nachher).getbbox()
    # Rahmen 40..160 / 30..120, dazu 8 % Rand je Seite
    assert 30 <= links <= 40 and 22 <= oben <= 30 and 160 <= rechts <= 171 and 120 <= unten <= 129
    farben = nachher.crop((45, 35, 155, 115)).getcolors(maxcolors=10000)
    assert farben is not None and len(farben) <= v.FELDER**2


@pytest.mark.parametrize("modus", ["RGB", "RGBA", "L", "P"])
def test_alle_farbmodi(modus):
    assert v.verpixeln(Image.new(modus, (80, 60)), [(0, 0, 1, 1)]).size == (80, 60)


@pytest.mark.parametrize(
    "daten",
    [
        None,
        [],
        "x",
        [{}],
        [{**BEREICH, "x": 1.2}],
        [{**BEREICH, "b": 0}],
        [{**BEREICH, "h": "nan"}],
        [BEREICH] * 21,
    ],
)
def test_ungueltige_bereiche(daten):
    with pytest.raises(ValidationError):
        v.bereiche_pruefen(daten)


@pytest.fixture
def speicher(monkeypatch):
    dateien = {}
    for modell in (Photo, Publication):
        s = modell._meta.get_field("image").storage
        monkeypatch.setattr(s, "open", lambda n, m="rb": io.BytesIO(dateien[n]))
        monkeypatch.setattr(s, "delete", dateien.pop)
        monkeypatch.setattr(
            s, "save", lambda n, inhalt, **kw: dateien.update({n: inhalt.read()}) or n
        )
    return dateien


def _mit_bild(objekt, dateien):
    puffer = io.BytesIO()
    _muster().save(puffer, format="JPEG")
    name = f"ordner/{objekt.pk}/cid-abc.jpg"
    dateien[name] = ContentFile(puffer.getvalue()).read()
    type(objekt).objects.filter(pk=objekt.pk).update(image=name)
    return name


@pytest.mark.django_db
@pytest.mark.parametrize(
    "fabrik,pfad", [(PhotoFactory, "photos"), (PublicationFactory, "publications")]
)
def test_verwaltung_verpixelt_und_altes_bild_verschwindet(fabrik, pfad, speicher):
    objekt = fabrik()
    alt = _mit_bild(objekt, speicher)
    url = f"/api/v1/communaute/{pfad}/{objekt.pk}/verpixeln/"
    client = APIClient()
    mitglied, _ = _user_avec_membre(Role.MEMBRE, "vp1@example.de")
    client.force_authenticate(mitglied)
    assert client.post(url, {"bereiche": [BEREICH]}, format="json").status_code == 403
    assert alt in speicher
    buero, _ = _user_avec_membre(Role.BUREAU_ADMIN, "vp2@example.de")
    client.force_authenticate(buero)
    antwort = client.post(url, {"bereiche": [BEREICH]}, format="json")
    assert antwort.status_code == 200, antwort.content
    objekt.refresh_from_db()
    assert alt not in speicher and objekt.image.name in speicher
    assert "/cid-" in objekt.image.name


@pytest.mark.django_db
def test_beitrag_ohne_bild(speicher):
    buero, _ = _user_avec_membre(Role.BUREAU_ADMIN, "vp3@example.de")
    client = APIClient()
    client.force_authenticate(buero)
    url = f"/api/v1/communaute/publications/{PublicationFactory().pk}/verpixeln/"
    assert client.post(url, {"bereiche": [BEREICH]}, format="json").status_code == 400

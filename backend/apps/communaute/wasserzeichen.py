"""CID-Zeichen in Album- und Neuigkeiten-Fotos (31.12.2026).

Das Zeichen wird fest eingerechnet, ein Original ohne Zeichen wird nicht aufbewahrt (Entscheidung
des Vereins). Neue Fotos bekommen es beim Hochladen, vorhandene über `alte_bilder_markieren`.
Ob ein Bild das Zeichen trägt, steht im Dateinamen : `cid-….jpg`.
"""

import io
import logging
import uuid
from functools import lru_cache
from pathlib import Path

from django.core.files.base import ContentFile
from PIL import Image

logger = logging.getLogger(__name__)

VORSATZ = "cid-"
ANTEIL = 0.26  # Breite des Zeichens im Verhältnis zur Bildbreite
DECKKRAFT = 0.72


@lru_cache(maxsize=1)
def _zeichen() -> Image.Image:
    pfad = Path(__file__).parent / "assets" / "wasserzeichen.png"
    bild = Image.open(pfad).convert("RGBA")
    bild.putalpha(bild.getchannel("A").point(lambda a: int(a * DECKKRAFT)))
    return bild


def markieren(bild: Image.Image) -> Image.Image:
    """Setzt das Zeichen unten rechts ein und behält den Farbmodus, soweit das Format ihn kann."""
    zeichen = _zeichen()
    breite = max(min(90, bild.width), int(bild.width * ANTEIL))
    # Hochformat und Panorama : höchstens ein Viertel der Bildhöhe.
    faktor = min(breite / zeichen.width, bild.height / 4 / zeichen.height)
    klein = zeichen.resize(
        (max(1, round(zeichen.width * faktor)), max(1, round(zeichen.height * faktor))),
        Image.LANCZOS,
    )
    rand = round(min(bild.size) * 0.02)
    ergebnis = bild.convert("RGBA")
    ergebnis.alpha_composite(
        klein, (max(0, bild.width - klein.width - rand), max(0, bild.height - klein.height - rand))
    )
    hat_alpha = bild.mode in ("RGBA", "LA", "PA") or "transparency" in bild.info
    return ergebnis if hat_alpha else ergebnis.convert("RGB")


def _felder():
    from .models import Photo, Publication

    return ((Photo, "image"), (Publication, "image"))


def bild_ersetzen(modell, feld: str, pk, alt: str, umwandeln) -> bool:
    """Rechnet das gespeicherte Bild mit `umwandeln(bild)` um. Der neue Dateiname trägt `cid-` ; die
    alte Datei wird sofort gelöscht. False, wenn das Bild inzwischen ersetzt oder gelöscht wurde."""
    spalte = modell._meta.get_field(feld)
    speicher = spalte.storage
    with speicher.open(alt, "rb") as datei:
        bild = Image.open(io.BytesIO(datei.read()))
        bild.load()
    puffer = io.BytesIO()
    optionen = {"quality": 88, "optimize": True} if bild.format == "JPEG" else {}
    umwandeln(bild).save(puffer, format=bild.format, **optionen)
    ordner, _, name = alt.rpartition("/")
    endung = name.rpartition(".")[2].lower()
    # Kurzer Name : Ordner mit zwei UUIDs lassen von den 100 Zeichen der Spalte nur 18 übrig.
    neu = speicher.save(
        f"{ordner}/{VORSATZ}{uuid.uuid4().hex[:10]}.{endung}",
        ContentFile(puffer.getvalue()),
        max_length=spalte.max_length,
    )
    # Erst wenn der Datensatz auf das neue Bild zeigt, verschwindet das alte.
    if not modell.objects.filter(pk=pk, **{feld: alt}).update(**{feld: neu}):
        speicher.delete(neu)  # inzwischen ersetzt oder gelöscht
        return False
    speicher.delete(alt)
    return True


def alte_bilder_markieren(hoechstens: int = 300) -> int:
    n = 0
    for modell, feld in _felder():
        offen = (
            modell.objects.exclude(**{feld: ""})
            .exclude(**{f"{feld}__isnull": True})
            .exclude(**{f"{feld}__contains": f"/{VORSATZ}"})
        )
        for pk, alt in offen.values_list("pk", feld)[: hoechstens - n]:
            try:
                n += bild_ersetzen(modell, feld, pk, alt, markieren)
            except Exception:  # noqa: BLE001 — ein defektes Bild hält die anderen nicht auf
                logger.warning("Wasserzeichen fehlgeschlagen : %s %s", modell.__name__, pk)
    return n

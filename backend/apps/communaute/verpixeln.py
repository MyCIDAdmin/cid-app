"""Gesichter in Album- und Neuigkeiten-Fotos unkenntlich machen (Wunsch Ghazi, 2027-01-01).

Die Verwaltung zieht Rahmen von Hand ; eine Gesichtserkennung gibt es bewusst nicht. Jeder Rahmen
wird auf wenige Farbfelder gemittelt und fest eingerechnet, die alte Datei wird gelöscht. Das
lässt sich nicht rückgängig machen.
"""

import math

from PIL import Image
from rest_framework.exceptions import ValidationError

from .wasserzeichen import VORSATZ, bild_ersetzen, markieren

HOECHSTENS = 20
MINDESTENS = 0.01  # kleinste Kantenlänge im Verhältnis zum Bild
RAND = 0.08  # Zugabe je Seite, damit Haaransatz und Kinn sicher verdeckt sind
FELDER = 5  # Farbfelder an der längeren Seite : zu wenig, um ein Gesicht zurückzurechnen


def bereiche_pruefen(daten) -> list[tuple[float, float, float, float]]:
    """`[{x, y, b, h}]` als Anteile des Bildes (0 bis 1), Ursprung oben links."""
    if not isinstance(daten, list) or not daten:
        raise ValidationError({"bereiche": "Mindestens ein Bereich ist nötig."})
    if len(daten) > HOECHSTENS:
        raise ValidationError({"bereiche": f"Höchstens {HOECHSTENS} Bereiche."})
    ergebnis = []
    for d in daten:
        try:
            x, y, b, h = (float(d[k]) for k in ("x", "y", "b", "h"))
        except (TypeError, KeyError, ValueError):
            raise ValidationError({"bereiche": "Jeder Bereich braucht x, y, b und h."})
        if not all(math.isfinite(w) for w in (x, y, b, h)) or not (
            0 <= x < 1 and 0 <= y < 1 and MINDESTENS <= b <= 1 and MINDESTENS <= h <= 1
        ):
            raise ValidationError({"bereiche": "Bereich liegt nicht im Bild oder ist zu klein."})
        ergebnis.append((x, y, b, h))
    return ergebnis


def verpixeln(bild: Image.Image, bereiche) -> Image.Image:
    ergebnis = bild.convert("RGBA") if bild.mode not in ("RGB", "RGBA", "L") else bild.copy()
    for x, y, b, h in bereiche:
        kasten = (
            max(0, math.floor((x - b * RAND) * bild.width)),
            max(0, math.floor((y - h * RAND) * bild.height)),
            min(bild.width, math.ceil((x + b * (1 + RAND)) * bild.width)),
            min(bild.height, math.ceil((y + h * (1 + RAND)) * bild.height)),
        )
        ausschnitt = ergebnis.crop(kasten)
        laenger = max(ausschnitt.size)
        klein = tuple(max(1, round(FELDER * s / laenger)) for s in ausschnitt.size)
        ergebnis.paste(
            ausschnitt.resize(klein, Image.BOX).resize(ausschnitt.size, Image.NEAREST), kasten[:2]
        )
    return ergebnis


def objekt_verpixeln(objekt, daten) -> None:
    """Für `Photo` und `Publication` (Feld `image`)."""
    bereiche = bereiche_pruefen(daten)
    if not objekt.image:
        raise ValidationError({"detail": "Dieser Beitrag hat kein Bild."})
    alt = objekt.image.name
    # Ein Bild, das noch auf sein CID-Zeichen wartet, bekommt es gleich mit.
    ohne_zeichen = f"/{VORSATZ}" not in alt

    def umwandeln(bild):
        neu = verpixeln(bild, bereiche)
        return markieren(neu) if ohne_zeichen else neu

    if not bild_ersetzen(type(objekt), "image", objekt.pk, alt, umwandeln):
        raise ValidationError({"detail": "Das Bild wurde inzwischen geändert. Bitte neu laden."})
    objekt.refresh_from_db()

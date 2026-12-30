"""Organigramm als PDF und PNG. Eine Seite, so groß wie der Inhalt (Druck passt sie an A4/A3 an).

Aufbau wie in der App : Solange es nur ein oberstes Kästchen gibt, steht es mittig ; darunter die
Bereiche als Spalten, tiefere Ebenen eingerückt."""

import base64
import io
import logging

from django.template.loader import render_to_string
from weasyprint import HTML

logger = logging.getLogger(__name__)
SPALTEN = 4


def _bild(url_quelle) -> str:
    """Foto als data-URI ; ohne Bild geht der Export trotzdem."""
    try:
        with url_quelle.open("rb") as datei:
            return "data:image/jpeg;base64," + base64.b64encode(datei.read()).decode()
    except Exception:
        logger.warning("Organigramm-Bild nicht lesbar", exc_info=True)
        return ""


def _initialen(name: str) -> str:
    teile = name.split()
    return "".join(t[0] for t in (teile[:1] + teile[-1:] if len(teile) > 1 else teile)).upper()


def baum(knoten: list[dict], sprache: str) -> list[dict]:
    from .models import OrgaPerson

    fotos = {
        str(p.pk): _bild(p.foto)
        for p in OrgaPerson.objects.filter(
            pk__in={k["person"]["id"] for k in knoten if k["person"] and k["person"]["foto"]}
        )
    }
    nach_id, wurzeln = {}, []
    for k in knoten:
        person = k["person"]
        eintrag = {
            "art": k["art"],
            "titel": k[f"titel_{sprache}"] or k["titel_de"],
            "aufgaben": k[f"aufgaben_{sprache}"] or k["aufgaben_de"],
            "name": person["name"] if person else "",
            "initialen": _initialen(person["name"]) if person else "",
            "foto": fotos.get(person["id"], "") if person else "",
            "vertretung": k["vertretung"]["name"] if k["vertretung"] else "",
            "kinder": [],
        }
        nach_id[k["id"]] = eintrag
        eltern = nach_id.get(k["parent"])
        (eltern["kinder"] if eltern else wurzeln).append(eintrag)
    return wurzeln


def als_pdf(knoten, *, sprache: str, stand, entwurf: bool = False) -> bytes:
    kopf, ebene = [], baum(knoten, sprache)
    while len(ebene) == 1:
        kopf.append(ebene[0])
        ebene = ebene[0]["kinder"]
    spalten = min(SPALTEN, max(1, len(ebene)))
    # Leere Plätze auffüllen, damit die letzte Reihe gleich breite Spalten behält.
    ebene = ebene + [None] * (-len(ebene) % spalten)
    html = render_to_string(
        "verein/organigramm.html",
        {
            "fr": sprache == "fr",
            "kopf": kopf,
            "reihen": [ebene[i : i + spalten] for i in range(0, len(ebene), spalten)],
            "breite": max(2, spalten) * 74 + 20,
            "stand": stand,
            "entwurf": entwurf,
        },
    )
    # Erst auf eine sehr hohe Seite setzen, dann auf die Höhe des Inhalts zuschneiden.
    dokument = HTML(string=html).render()
    ende = max(
        (
            b.position_y + b.height
            for b in dokument.pages[0]._page_box.descendants()
            if b.element_tag == "footer"
        ),
        default=0,
    )
    if len(dokument.pages) == 1 and ende:
        dokument.pages[0].height = ende + 24
    return dokument.write_pdf()


def als_png(pdf: bytes) -> bytes:
    import pypdfium2

    dokument = pypdfium2.PdfDocument(pdf)
    try:
        bild = dokument[0].render(scale=2).to_pil()
    finally:
        dokument.close()
    puffer = io.BytesIO()
    bild.save(puffer, "PNG", optimize=True)
    return puffer.getvalue()

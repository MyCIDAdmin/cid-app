"""Organigramm : Momentaufnahme, Sichtbarkeit je Betrachter, Veröffentlichen, Zustimmung."""

from __future__ import annotations

import io
from datetime import date, timedelta

from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import F, Max, Q
from django.utils import timezone
from django.utils.html import escape
from PIL import Image, ImageOps
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.communaute.validators import valider_et_reencoder_photo
from apps.membres.models import StatutMembre
from apps.projets.hilfe import darf_veroeffentlichen
from apps.projets.models import (
    ArtStelle,
    HilfeAngebot,
    ProjetStelle,
    SichtbarkeitStelle,
    StatutAngebot,
    StatutStelle,
)

from .models import OrgaKnoten, OrgaPerson, OrgaStand

SEITE = "page_organigramm"
SEITE_VEROEFFENTLICHEN = "page_organigramm_veroeffentlichen"
SEITE_UEBER_UNS = "page_ueber_uns"
FOTO_PX = 480
INITIATIV = "Initiativbewerbung: "

_FELDER = ("art", "titel_de", "titel_fr", "aufgaben_de", "aufgaben_fr", "ausschreibung")
_VERWEISE = ("parent", "person", "vertretung", "stelle")
_DATEN = ("amtszeit_von", "amtszeit_bis")


def aktives_mitglied(user):
    membre = getattr(user, "membre", None) if getattr(user, "is_authenticated", False) else None
    return membre if membre is not None and membre.statut == StatutMembre.ACTIF else None


# --- Momentaufnahme ---------------------------------------------------------------------------


def momentaufnahme() -> list[dict]:
    """Der Entwurf als JSON, ohne Namen und Bilder. Eltern stehen immer vor ihren Kindern."""
    nach_eltern: dict = {}
    for k in OrgaKnoten.objects.order_by("reihenfolge", "titel_de", "id"):
        nach_eltern.setdefault(k.parent_id, []).append(k)
    ergebnis = []

    def besuche(eltern_id):
        for platz, k in enumerate(nach_eltern.get(eltern_id, [])):
            eintrag = {"id": str(k.id), "reihenfolge": platz}
            eintrag.update({f: getattr(k, f) for f in _FELDER})
            for f in _VERWEISE:
                wert = getattr(k, f"{f}_id")
                eintrag[f] = str(wert) if wert else None
            for f in _DATEN:
                wert = getattr(k, f)
                eintrag[f] = wert.isoformat() if wert else None
            ergebnis.append(eintrag)
            besuche(k.id)

    besuche(None)
    return ergebnis


def aktueller_stand() -> OrgaStand | None:
    return OrgaStand.objects.first()


def ist_geaendert() -> bool:
    stand = aktueller_stand()
    return momentaufnahme() != (stand.daten if stand else [])


# --- Wer sieht was ----------------------------------------------------------------------------


def person_ansicht(person: OrgaPerson, *, oeffentlich: bool, betrachter=None) -> dict | None:
    """Was ein Betrachter von einer Person sieht ; None = nur die Funktion.

    Öffentlich nur mit ausdrücklicher Zustimmung. Angemeldete sehen den Namen auch vor der
    Entscheidung (sie kennen ihn aus der App), das Bild erst mit Zustimmung."""
    s = OrgaPerson.Sichtbarkeit
    if person.sichtbarkeit == s.KEINE:
        return None
    if oeffentlich and person.sichtbarkeit != s.OEFFENTLICH:
        return None
    zugestimmt = person.sichtbarkeit in (s.OEFFENTLICH, s.INTERN)
    foto = person.foto.url if person.foto and person.mit_bild and zugestimmt else None
    ansicht = {"id": str(person.id), "name": person.anzeigename, "foto": foto, "kontakt": None}
    if (
        not oeffentlich
        and betrachter is not None
        and person.membre_id
        and person.membre_id != betrachter.id
        and person.membre.user_id
    ):
        ansicht["kontakt"] = str(person.membre_id)
    return ansicht


def _stelle_ansicht(stelle: ProjetStelle, *, oeffentlich: bool) -> dict | None:
    if stelle.status != StatutStelle.OFFEN:
        return None
    if oeffentlich and stelle.sichtbarkeit != SichtbarkeitStelle.OEFFENTLICH:
        return None
    return {"id": str(stelle.id), "titel": stelle.titel, "frist": stelle.frist}


def ansicht(daten: list[dict], *, oeffentlich: bool, user=None) -> list[dict]:
    """Knotenliste für die Anzeige ; Personen und Stellen immer nach dem heutigen Stand."""
    personen = {
        str(p.id): p
        for p in OrgaPerson.objects.select_related("membre").filter(
            id__in={k[f] for k in daten for f in ("person", "vertretung") if k.get(f)}
        )
    }
    stellen = {
        str(s.id): s
        for s in ProjetStelle.objects.filter(id__in={k["stelle"] for k in daten if k.get("stelle")})
    }
    betrachter = aktives_mitglied(user) if user is not None else None
    ergebnis = []
    for k in daten:
        person, vertretung = personen.get(k["person"]), personen.get(k["vertretung"])
        stelle = stellen.get(k["stelle"])
        gezeigt = {"oeffentlich": oeffentlich, "betrachter": betrachter}
        p = person_ansicht(person, **gezeigt) if person else None
        ergebnis.append(
            {
                **{f: k[f] for f in ("id", "parent", *_FELDER)},
                "besetzt": person is not None,
                "person": p,
                "vertretung": person_ansicht(vertretung, **gezeigt) if vertretung else None,
                # Ohne sichtbaren Namen sagt auch die Amtszeit etwas über die Person aus.
                "amtszeit_von": k["amtszeit_von"] if p else None,
                "amtszeit_bis": k["amtszeit_bis"] if p else None,
                "stelle": _stelle_ansicht(stelle, oeffentlich=oeffentlich) if stelle else None,
            }
        )
    return ergebnis


# --- Bearbeiten -------------------------------------------------------------------------------


def pruefe_eltern(knoten: OrgaKnoten | None, parent: OrgaKnoten | None) -> None:
    """Kein Kreis : Ein Kästchen darf nicht unter sich selbst hängen."""
    besucht = 0
    while knoten is not None and parent is not None:
        if parent.pk == knoten.pk or besucht > 100:
            raise ValidationError(
                {"parent": "Ein Kästchen kann nicht unter sich selbst eingeordnet werden."}
            )
        parent, besucht = parent.parent, besucht + 1


def ans_ende(parent) -> int:
    letzte = OrgaKnoten.objects.filter(parent=parent).aggregate(x=Max("reihenfolge"))["x"]
    return 0 if letzte is None else letzte + 1


@transaction.atomic
def verschiebe(knoten: OrgaKnoten, schritt: int) -> None:
    geschwister = list(
        OrgaKnoten.objects.select_for_update()
        .filter(parent=knoten.parent)
        .order_by("reihenfolge", "titel_de", "id")
    )
    alt = next(i for i, k in enumerate(geschwister) if k.pk == knoten.pk)
    neu = max(0, min(len(geschwister) - 1, alt + schritt))
    geschwister.insert(neu, geschwister.pop(alt))
    for platz, k in enumerate(geschwister):
        if k.reihenfolge != platz:
            OrgaKnoten.objects.filter(pk=k.pk).update(reihenfolge=platz)


def setze_foto(person: OrgaPerson, datei, *, selbst: bool) -> None:
    """Quadratisch zugeschnitten und klein. Tauscht das Büro das Bild einer Person mit Konto aus,
    gilt die frühere Zustimmung zum Bild nicht mehr."""
    geprueft = valider_et_reencoder_photo(datei)
    bild = ImageOps.fit(
        Image.open(geprueft).convert("RGB"), (FOTO_PX, FOTO_PX), centering=(0.5, 0.35)
    )
    puffer = io.BytesIO()
    bild.save(puffer, "JPEG", quality=86, optimize=True)
    loesche_foto(person, speichern=False)
    name = geprueft.name.rsplit(".", 1)[0] + ".jpg"
    person.foto.save(name, ContentFile(puffer.getvalue()), save=False)
    if person.membre_id and not selbst:
        person.mit_bild = False
        person.angefragt_am = None
    person.save()


def loesche_foto(person: OrgaPerson, *, speichern: bool = True) -> None:
    if person.foto:
        storage, name = person.foto.storage, person.foto.name
        transaction.on_commit(lambda: storage.delete(name), robust=True)
        person.foto = None
    person.mit_bild = person.mit_bild and not speichern
    if speichern:
        person.save(update_fields=["foto", "mit_bild"])


def raeume_personen_auf() -> None:
    """Datensparsamkeit nach dem Veröffentlichen : Wer weder im Entwurf noch im sichtbaren Stand
    steht, verliert das Bild ; wer auch in keinem früheren Stand vorkommt, wird ganz entfernt."""

    def ids(staende):
        return {
            k[f] for s in staende for k in s.daten for f in ("person", "vertretung") if k.get(f)
        }

    staende = list(OrgaStand.objects.all())
    sichtbar, frueher = ids(staende[:1]), ids(staende)
    for person in OrgaPerson.objects.filter(aemter=None, vertretungen=None).exclude(
        id__in=sichtbar
    ):
        if str(person.pk) in frueher:
            loesche_foto(person)
        else:
            loesche_foto(person, speichern=False)
            person.delete()


# --- Veröffentlichen --------------------------------------------------------------------------


@transaction.atomic
def veroeffentliche(user, notiz: str = "") -> OrgaStand:
    from .notifications import frage_zustimmung_an

    if not OrgaKnoten.objects.exists():
        raise ValidationError({"detail": "Das Organigramm ist noch leer."})
    # Eine besetzte Stelle ist nicht mehr ausgeschrieben.
    for k in OrgaKnoten.objects.exclude(art=OrgaKnoten.Art.FREI).filter(
        Q(stelle__isnull=False) | ~Q(ausschreibung=OrgaKnoten.Ausschreibung.KEINE)
    ):
        if k.stelle_id and k.stelle.status == StatutStelle.OFFEN:
            k.stelle.status = StatutStelle.BESETZT
            k.stelle.save(update_fields=["status", "updated_at"])
        k.stelle, k.ausschreibung = None, OrgaKnoten.Ausschreibung.KEINE
        k.save(update_fields=["stelle", "ausschreibung", "updated_at"])
    letzte = OrgaStand.objects.select_for_update().first()
    stand = OrgaStand.objects.create(
        nummer=(letzte.nummer if letzte else 0) + 1,
        daten=momentaufnahme(),
        notiz=notiz[:200].strip(),
        veroeffentlicht_von=user,
    )
    anfragen = list(
        OrgaPerson.objects.filter(membre__isnull=False, angefragt_am__isnull=True)
        .filter(Q(aemter__isnull=False) | Q(vertretungen__isnull=False))
        .select_related("membre__user")
        .distinct()
    )
    for person in anfragen:
        person.angefragt_am = timezone.now()
        person.save(update_fields=["angefragt_am"])
    transaction.on_commit(lambda: [frage_zustimmung_an(p) for p in anfragen], robust=True)
    return stand


@transaction.atomic
def stelle_wieder_her(stand: OrgaStand) -> None:
    """Ersetzt den Entwurf durch einen früheren Stand. Sichtbar erst mit „Veröffentlichen“."""
    OrgaKnoten.objects.update(parent=None)
    OrgaKnoten.objects.all().delete()
    personen = {str(p) for p in OrgaPerson.objects.values_list("pk", flat=True)}
    stellen = {str(s) for s in ProjetStelle.objects.values_list("pk", flat=True)}
    for k in stand.daten:
        OrgaKnoten.objects.create(
            id=k["id"],
            reihenfolge=k["reihenfolge"],
            parent_id=k["parent"],
            person_id=k["person"] if k["person"] in personen else None,
            vertretung_id=k["vertretung"] if k["vertretung"] in personen else None,
            stelle_id=k["stelle"] if k["stelle"] in stellen else None,
            **{f: k[f] for f in _FELDER},
            **{f: date.fromisoformat(k[f]) if k[f] else None for f in _DATEN},
        )


# --- Freie Stellen ----------------------------------------------------------------------------


@transaction.atomic
def schreibe_aus(knoten: OrgaKnoten, user, *, oeffentlich: bool, frist=None) -> ProjetStelle:
    """Macht aus einem freien Kästchen ein Gesuch in „Hilfe gesucht“."""
    if not darf_veroeffentlichen(user):
        raise PermissionDenied("Dafür brauchst du das Recht „Hilfegesuche veröffentlichen“.")
    if knoten.art != OrgaKnoten.Art.FREI:
        raise ValidationError({"detail": "Nur eine freie Stelle kann ausgeschrieben werden."})
    if knoten.stelle_id and knoten.stelle.status == StatutStelle.OFFEN:
        raise ValidationError({"detail": "Diese Stelle ist schon ausgeschrieben."})
    if frist is not None and frist < timezone.localdate():
        raise ValidationError({"frist": "Die Frist liegt in der Vergangenheit."})
    punkte = "".join(f"<li>{escape(a)}</li>" for a in knoten.aufgaben_de)
    stelle = ProjetStelle.objects.create(
        titel=knoten.titel_de,
        beschreibung=f"<ul>{punkte}</ul>" if punkte else "",
        art=ArtStelle.DAUERHAFT,
        anzahl=1,
        frist=frist,
        sichtbarkeit=(
            SichtbarkeitStelle.OEFFENTLICH if oeffentlich else SichtbarkeitStelle.MITGLIEDER
        ),
        created_by=getattr(user, "membre", None),
    )
    knoten.stelle = stelle
    knoten.ausschreibung = OrgaKnoten.Ausschreibung.GESUCH
    knoten.save()
    return stelle


@transaction.atomic
def bewirb_initiativ(knoten_id: str, user, *, nachricht: str, verfuegbarkeit: str) -> HilfeAngebot:
    """Initiativbewerbung auf ein veröffentlichtes freies Kästchen = Angebot in „Hilfe gesucht“."""
    from apps.projets.notifications import notifier_angebot_neu

    membre = aktives_mitglied(user)
    if membre is None:
        raise PermissionDenied("Nur aktive Mitglieder können sich bewerben.")
    stand = aktueller_stand()
    k = next((k for k in stand.daten if k["id"] == str(knoten_id)), None) if stand else None
    if (
        k is None
        or k["art"] != OrgaKnoten.Art.FREI
        or k["ausschreibung"] != OrgaKnoten.Ausschreibung.INITIATIV
    ):
        raise ValidationError({"detail": "Auf diese Stelle kann man sich gerade nicht bewerben."})
    titel = (INITIATIV + k["titel_de"])[:120]
    if HilfeAngebot.objects.filter(membre=membre, titel=titel, status=StatutAngebot.OFFEN).exists():
        raise ValidationError({"detail": "Du hast dich auf diese Stelle bereits beworben."})
    angebot = HilfeAngebot.objects.create(
        membre=membre,
        titel=titel,
        beschreibung=f"<p>{escape(nachricht[:2000].strip())}</p>" if nachricht.strip() else "",
        verfuegbarkeit=verfuegbarkeit[:200].strip(),
    )
    transaction.on_commit(lambda: notifier_angebot_neu(angebot), robust=True)
    return angebot


def ende_naht(heute: date, tage: int = 60):
    """Ämter, deren Amtszeit in den nächsten `tage` Tagen endet (oder schon vorbei ist) und an deren
    Ende noch nicht erinnert wurde."""
    return (
        OrgaKnoten.objects.filter(
            person__isnull=False, amtszeit_bis__lte=heute + timedelta(days=tage)
        )
        .exclude(erinnert_fuer=F("amtszeit_bis"))
        .select_related("person__membre")
        .order_by("amtszeit_bis")
    )

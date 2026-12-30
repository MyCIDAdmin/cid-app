import hashlib

from django.contrib.contenttypes.models import ContentType

from . import deepl
from .models import SPRACHEN, TextUebersetzung, Uebersetzung
from .registry import HTML_FELDER, LISTEN_TEXTE, UEBERSETZBAR, schluessel


def hash_von(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def felder_von(obj) -> list[str]:
    return UEBERSETZBAR.get(schluessel(obj), [])


def uebersetze_objekt(obj, *, erzwingen: bool = False) -> int:
    """Übersetzt alle registrierten Felder von `obj` in die fehlenden Sprachen. Eine vorhandene
    Übersetzung bleibt (auch eine manuell korrigierte), solange der Originaltext unverändert
    ist ; `erzwingen` übersetzt alles neu. Rückgabe: Anzahl neu geschriebener Übersetzungen."""
    if not deepl.ist_aktiv():
        return 0
    ct = ContentType.objects.get_for_model(obj)
    geschrieben = 0
    for feld in felder_von(obj):
        original = (getattr(obj, feld, "") or "").strip()
        vorhandene = {
            u.sprache: u
            for u in Uebersetzung.objects.filter(content_type=ct, objekt_id=str(obj.pk), feld=feld)
        }
        if not original:
            Uebersetzung.objects.filter(content_type=ct, objekt_id=str(obj.pk), feld=feld).delete()
            continue
        quell_hash = hash_von(original)
        aktuell = {s for s, u in vorhandene.items() if u.quell_hash == quell_hash and not erzwingen}
        for sprache in SPRACHEN:
            if sprache in aktuell:
                continue
            ergebnis = deepl.uebersetzen(original, sprache, html=feld in HTML_FELDER)
            if ergebnis is None:
                continue
            text, erkannt = ergebnis
            if erkannt == sprache:
                # Original ist bereits in dieser Sprache : Originaltext als "aktuell" vermerken,
                # damit bei der nächsten Speicherung kein weiterer API-Aufruf nötig ist.
                text = original
            Uebersetzung.objects.update_or_create(
                content_type=ct,
                objekt_id=str(obj.pk),
                feld=feld,
                sprache=sprache,
                defaults={"text": text, "quell_hash": quell_hash, "automatisch": True},
            )
            geschrieben += 1
    return geschrieben + _uebersetze_texte(texte_von(obj), erzwingen=erzwingen)


def uebersetzungen_von(obj) -> dict:
    """{feld: {sprache: text}} — nur vorhandene, zum aktuellen Original passende Übersetzungen."""
    felder = felder_von(obj)
    if not felder:
        return {}
    ct = ContentType.objects.get_for_model(obj)
    ergebnis: dict = {}
    hashes = {f: hash_von((getattr(obj, f, "") or "").strip()) for f in felder}
    for u in Uebersetzung.objects.filter(content_type=ct, objekt_id=str(obj.pk), feld__in=felder):
        if u.quell_hash == hashes.get(u.feld) and u.text:
            ergebnis.setdefault(u.feld, {})[u.sprache] = u.text
    return ergebnis


def texte_von(obj) -> list[str]:
    """Texte des registrierten Listen-Feldes, jeder nur einmal."""
    feld, schluessel_ = LISTEN_TEXTE.get(schluessel(obj), (None, ""))
    eintraege = getattr(obj, feld, None) or [] if feld else []
    texte = (str(e.get(schluessel_) or "").strip() for e in eintraege if isinstance(e, dict))
    return list(dict.fromkeys(t for t in texte if t))


def feld_von_text(text: str) -> str:
    """Name, unter dem die Verwaltung einen Listen-Text anspricht (unabhängig von der Position)."""
    return f"eintrag_{hash_von(text)[:16]}"


def _uebersetze_texte(texte: list[str], *, erzwingen: bool = False) -> int:
    geschrieben = 0
    for original in texte:
        quell_hash = hash_von(original)
        aktuell = set(
            TextUebersetzung.objects.filter(quell_hash=quell_hash).values_list("sprache", flat=True)
        )
        for sprache in SPRACHEN:
            if sprache in aktuell and not erzwingen:
                continue
            ergebnis = deepl.uebersetzen(original, sprache, html=False)
            if ergebnis is None:
                continue
            text, erkannt = ergebnis
            TextUebersetzung.objects.update_or_create(
                quell_hash=quell_hash,
                sprache=sprache,
                defaults={"text": original if erkannt == sprache else text, "automatisch": True},
            )
            geschrieben += 1
    return geschrieben


def mit_uebersetzungen(eintraege: list | None, schluessel_: str = "texte_fr") -> list:
    """Kopie der Liste ; jeder Eintrag bekommt ``uebersetzungen`` wie ein übersetzbares Objekt
    ({schluessel: {sprache: text}}), sofern es welche gibt."""
    eintraege = eintraege or []
    hashes = {
        hash_von(str(e.get(schluessel_) or "").strip()) for e in eintraege if isinstance(e, dict)
    }
    if not hashes:
        return eintraege
    gefunden: dict = {}
    for u in TextUebersetzung.objects.filter(quell_hash__in=hashes):
        gefunden.setdefault(u.quell_hash, {})[u.sprache] = u.text
    ergebnis = []
    for e in eintraege:
        sprachen = (
            gefunden.get(hash_von(str(e.get(schluessel_) or "").strip()))
            if isinstance(e, dict)
            else None
        )
        ergebnis.append({**e, "uebersetzungen": {schluessel_: sprachen}} if sprachen else e)
    return ergebnis


def _text_manuell_speichern(original: str, sprache: str, text: str) -> None:
    eintrag = {"quell_hash": hash_von(original), "sprache": sprache}
    if not text.strip():
        TextUebersetzung.objects.filter(**eintrag).delete()
        return
    TextUebersetzung.objects.update_or_create(
        **eintrag, defaults={"text": text.strip(), "automatisch": False}
    )


def manuell_speichern(obj, feld: str, sprache: str, text: str) -> None:
    listen_text = next((t for t in texte_von(obj) if feld_von_text(t) == feld), None)
    if listen_text is not None and sprache in SPRACHEN:
        _text_manuell_speichern(listen_text, sprache, text)
        return
    if feld not in felder_von(obj) or sprache not in SPRACHEN:
        raise ValueError("feld/sprache")
    original = (getattr(obj, feld, "") or "").strip()
    ct = ContentType.objects.get_for_model(obj)
    if not text.strip():
        Uebersetzung.objects.filter(
            content_type=ct, objekt_id=str(obj.pk), feld=feld, sprache=sprache
        ).delete()
        return
    Uebersetzung.objects.update_or_create(
        content_type=ct,
        objekt_id=str(obj.pk),
        feld=feld,
        sprache=sprache,
        defaults={"text": text, "quell_hash": hash_von(original), "automatisch": False},
    )

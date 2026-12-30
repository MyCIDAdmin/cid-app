from celery import shared_task
from django.utils import timezone

from .models import OrgaKnoten


@shared_task
def erinnere_amtszeiten_task() -> int:
    """Täglich : Das Büro bekommt 60 Tage vor dem Ende einer Amtszeit eine Erinnerung."""
    from .notifications import erinnere_amtszeiten
    from .services import ende_naht

    knoten = list(ende_naht(timezone.localdate()))
    if knoten:
        erinnere_amtszeiten(knoten)
        for k in knoten:
            OrgaKnoten.objects.filter(pk=k.pk).update(erinnert_fuer=k.amtszeit_bis)
    return len(knoten)


@shared_task
def uebersetze_knoten_task(knoten_id: str) -> bool:
    """Füllt leere französische Felder mit DeepL ; Eingetragenes bleibt unverändert."""
    from apps.uebersetzung import deepl

    k = OrgaKnoten.objects.filter(pk=knoten_id).first()
    if k is None or not deepl.ist_aktiv():
        return False
    neu = {}
    if not k.titel_fr:
        kontext = "Amt oder Bereich im Organigramm eines Vereins. " + "; ".join(k.aufgaben_de)
        ergebnis = deepl.uebersetzen(k.titel_de, "fr", quelle="de", kontext=kontext)
        if ergebnis:
            neu["titel_fr"] = ergebnis[0][:100]
    if k.aufgaben_de and not k.aufgaben_fr:
        ergebnisse = [deepl.uebersetzen(a, "fr", quelle="de") for a in k.aufgaben_de]
        if all(ergebnisse):
            neu["aufgaben_fr"] = [e[0][:200] for e in ergebnisse]
    # Nur schreiben, wenn der deutsche Text inzwischen nicht geändert wurde.
    if neu:
        OrgaKnoten.objects.filter(
            pk=k.pk, titel_de=k.titel_de, aufgaben_de=k.aufgaben_de, titel_fr=k.titel_fr
        ).update(**neu)
    return bool(neu)

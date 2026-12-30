"""Daten nach Ablauf ihrer Frist entfernen (30.12.2026, Fristen von Ghazi bestätigt).

- Essenswunsch und Bemerkung einer Anmeldung : 30 Tage nach der Veranstaltung geleert
- Nachweis für einen Rabatt (Datei) : 90 Tage nach der Prüfung gelöscht
- Abgeschlossene Support-Anfragen : nach 2 Jahren gelöscht
- Anmeldungen und Treffen : nach 3 Jahren ohne Namen, Eintrittstickets gelöscht
- Fahrgemeinschaften : nach 3 Jahren gelöscht

Zahlungen sind nicht betroffen, für sie gelten die Aufbewahrungsfristen der Belege.
"""

from datetime import timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

ESSEN_TAGE = 30
NACHWEIS_TAGE = 90
SUPPORT_TAGE = 2 * 365
ANMELDUNG_TAGE = 3 * 365


def _nachweise(grenze) -> int:
    from apps.adhesions.models import JustificatifRabais

    n = 0
    for j in JustificatifRabais.objects.exclude(fichier="").filter(
        Q(date_decision__lt=grenze)
        | Q(date_decision__isnull=True, souscription__campagne__date_fin__lt=grenze.date())
    ):
        speicher, name = j.fichier.storage, j.fichier.name
        speicher.delete(name)  # erst die Datei : schlägt das fehl, bleibt der Verweis erhalten
        JustificatifRabais.objects.filter(pk=j.pk).update(fichier="")
        n += 1
    return n


@transaction.atomic
def _anmeldungen(tag) -> int:
    from apps.eintritt.models import Eintrittsticket
    from apps.evenements.models import Covoiturage, Inscription
    from apps.regionen.models import Teilnahme

    alt = Inscription.objects.filter(membre__isnull=False).filter(
        Q(evenement__date_fin__lt=tag)
        | Q(evenement__date_fin__isnull=True, evenement__date_evenement__lt=tag)
    )
    treffen = Teilnahme.objects.filter(user__isnull=False, veranstaltung__datum__lt=tag)
    Eintrittsticket.objects.filter(Q(inscription__in=alt) | Q(teilnahme__in=treffen)).delete()
    fahrten = Covoiturage.objects.filter(date_trajet__lt=tag)
    n = fahrten.count()
    fahrten.delete()
    return n + alt.update(membre=None) + treffen.update(user=None)


def anwenden(jetzt=None) -> dict:
    from apps.evenements.models import Inscription, RegimeAlimentaire
    from apps.support.models import Ticket

    jetzt = jetzt or timezone.now()
    heute = timezone.localdate(jetzt)
    essen_bis = heute - timedelta(days=ESSEN_TAGE)
    support = Ticket.objects.filter(geschlossen_am__lt=jetzt - timedelta(days=SUPPORT_TAGE))
    ergebnis = {
        "essenswuensche": Inscription.objects.filter(
            Q(evenement__date_fin__lt=essen_bis)
            | Q(evenement__date_fin__isnull=True, evenement__date_evenement__lt=essen_bis)
        )
        .exclude(regime_alimentaire=RegimeAlimentaire.AUCUN, remarques="")
        .update(regime_alimentaire=RegimeAlimentaire.AUCUN, remarques=""),
        "nachweise": _nachweise(jetzt - timedelta(days=NACHWEIS_TAGE)),
        "support": support.count(),
        "anmeldungen": _anmeldungen(heute - timedelta(days=ANMELDUNG_TAGE)),
    }
    support.delete()
    return ergebnis

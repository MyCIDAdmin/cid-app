"""Teilzahlungen : ein Betrag geht in mehreren Teilen ein (Ghazi, 30.12.2026).

Die Zahlung bleibt offen, bis die Summe der Teile den Betrag erreicht. Mitgliedschaft, Anmeldung
oder Bestellung gelten erst dann als bezahlt ; der letzte Teil löst die normale Bestätigung aus.
Offene Zahlungen mit Teilzahlung werden nie automatisch storniert."""

from datetime import datetime, time
from decimal import Decimal

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from . import bestaetigungen
from .models import (
    Cotisation,
    HinweisQuelle,
    HistoriqueStatutCotisation,
    ModePaiement,
    StatutCotisation,
    Teilzahlung,
)

NULL = Decimal("0.00")
OFFEN = (StatutCotisation.EN_ATTENTE, StatutCotisation.ECHOUEE)


def _aktive(quelle: str):
    return Teilzahlung.objects.filter(quelle=quelle, storniert_am__isnull=True)


def bezahlt(quelle: str, objekt_id) -> Decimal:
    return _aktive(quelle).filter(objekt_id=objekt_id).aggregate(s=Sum("betrag"))["s"] or NULL


def summen(quelle: str, ids) -> dict:
    return dict(
        _aktive(quelle)
        .filter(objekt_id__in=list(ids))
        .order_by()
        .values_list("objekt_id")
        .annotate(s=Sum("betrag"))
    )


def betrag_von(quelle: str, objekt) -> Decimal:
    return objekt.montant if quelle == HinweisQuelle.COTISATION else objekt.montant_du


def rest(quelle: str, objekt) -> Decimal:
    return max(betrag_von(quelle, objekt) - bezahlt(quelle, objekt.pk), NULL)


def ist_offen(quelle: str, objekt) -> bool:
    if quelle == HinweisQuelle.COTISATION:
        return objekt.statut in OFFEN
    from apps.boutique.zahlungen import zahlung_offen

    return zahlung_offen(objekt)


def zeitpunkt(datum):
    """Heute mit Uhrzeit, sonst der Beginn des Tages."""
    if datum is None or datum == timezone.localdate():
        return timezone.now()
    return timezone.make_aware(datetime.combine(datum, time.min))


def gesperrt(quelle: str, objekt_id):
    """Die Zahlung mit Sperre laden (innerhalb einer Transaktion)."""
    if quelle == HinweisQuelle.COTISATION:
        objekt = Cotisation.objects.select_for_update().filter(pk=objekt_id).first()
    elif quelle == HinweisQuelle.COMMANDE:
        from apps.boutique.models import Commande

        objekt = Commande.objects.select_for_update().filter(pk=objekt_id).first()
    else:
        raise ValidationError({"quelle": "Für das Tippspiel gibt es keine Teilzahlungen."})
    if objekt is None:
        raise ValidationError({"objekt": "Diese Zahlung gibt es nicht."})
    return objekt


def bestaetige_cotisation(c: Cotisation, *, datum=None, mode="", von=None, motif="") -> None:
    """Der eine Weg, eine Zahlung von Hand als vollständig bezahlt zu bestätigen."""
    from .notifications import notifier_paiement_confirme

    if mode:
        c.mode_paiement = mode
    if datum:
        c.date_paiement = zeitpunkt(datum)
    vorher, c.statut = c.statut, StatutCotisation.PAYEE
    c.save()
    HistoriqueStatutCotisation.objects.create(
        cotisation=c,
        ancien_statut=vorher,
        nouveau_statut=StatutCotisation.PAYEE,
        motif=motif,
        modifie_par=getattr(von, "membre", None),
    )
    bestaetigungen.merken(HinweisQuelle.COTISATION, c.pk, von)
    notifier_paiement_confirme(c)


def rest_ausgleichen(quelle: str, objekt, *, datum=None, mode="", von=None) -> None:
    """Wird eine Zahlung mit Teilzahlungen als ganz bezahlt bestätigt, war der offene Rest der
    letzte Teil : er wird mit eingetragen, damit die Teile den Betrag ergeben."""
    if not _aktive(quelle).filter(objekt_id=objekt.pk).exists():
        return
    offen = rest(quelle, objekt)
    if offen > 0:
        Teilzahlung.objects.create(
            quelle=quelle,
            objekt_id=objekt.pk,
            betrag=offen,
            datum=datum or timezone.localdate(),
            mode_paiement=mode,
            erfasst_von=von,
        )


def erfassen(quelle: str, objekt_id, *, betrag, datum, mode, notiz="", von=None) -> Teilzahlung:
    from . import korrekturmails

    with transaction.atomic():
        objekt = gesperrt(quelle, objekt_id)
        if not ist_offen(quelle, objekt):
            raise ValidationError({"objekt": "Diese Zahlung ist nicht mehr offen."})
        offen = rest(quelle, objekt)
        if betrag > offen:
            raise ValidationError(
                {"betrag": f"Offen sind nur noch {offen:.2f} €.".replace(".", ",", 1)}
            )
        teil = Teilzahlung.objects.create(
            quelle=quelle,
            objekt_id=objekt.pk,
            betrag=betrag,
            datum=datum,
            mode_paiement=mode,
            notiz=notiz,
            erfasst_von=von,
        )
        if betrag < offen:
            korrekturmails.teilzahlung_erhalten(quelle, objekt, teil, offen - betrag)
        elif quelle == HinweisQuelle.COTISATION:
            bestaetige_cotisation(
                objekt, datum=datum, mode=mode, von=von, motif="Letzte Teilzahlung"
            )
        else:
            from apps.boutique.zahlungen import bestaetige_bestellung

            bestaetige_bestellung(objekt, datum=datum, mode=mode, von=von)
    return teil


def modes(quelle: str) -> list[str]:
    if quelle == HinweisQuelle.COTISATION:
        return list(ModePaiement.values)
    from apps.boutique.models import ModePaiementCommande

    return list(ModePaiementCommande.values)

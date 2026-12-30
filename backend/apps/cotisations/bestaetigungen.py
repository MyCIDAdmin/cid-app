"""Merkt sich, wer eine Zahlung von Hand bestätigt hat (für das schnelle Zurücksetzen)."""

from datetime import timedelta

from django.utils import timezone

from .models import Zahlungsbestaetigung

FRIST = timedelta(hours=24)


def merken(quelle: str, objekt_id, user) -> None:
    if user is None:
        return
    Zahlungsbestaetigung.objects.update_or_create(
        quelle=quelle, objekt_id=objekt_id, defaults={"von": user, "am": timezone.now()}
    )


def eigene_frische(quelle: str, ids, user) -> set:
    """Zahlungen, die `user` selbst in den letzten 24 Stunden bestätigt hat."""
    if user is None or not user.is_authenticated:
        return set()
    return set(
        Zahlungsbestaetigung.objects.filter(
            quelle=quelle, objekt_id__in=list(ids), von=user, am__gte=timezone.now() - FRIST
        ).values_list("objekt_id", flat=True)
    )


def vergessen(quelle: str, objekt_id) -> None:
    Zahlungsbestaetigung.objects.filter(quelle=quelle, objekt_id=objekt_id).delete()

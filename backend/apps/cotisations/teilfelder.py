"""Zusatzfelder „schon bezahlt“ und „Korrektur wartet“ für Zahlung und Bestellung, mit einer
Abfrage je Seite statt einer je Zeile."""

from rest_framework import serializers

from .models import KorrekturStatus, Zahlungskorrektur
from .teilzahlungen import summen


class TeilzahlungsFelder(serializers.Serializer):
    teil_quelle = ""

    teil_bezahlt = serializers.SerializerMethodField()
    korrektur_offen = serializers.SerializerMethodField()

    def _nachschlagen(self, objekt):
        karte = getattr(self, "_teil_karte", {})
        if objekt.pk not in karte:
            liste = getattr(self.parent, "instance", None)
            ids = {objekt.pk}
            if isinstance(self.parent, serializers.ListSerializer) and isinstance(liste, list):
                ids |= {o.pk for o in liste}
            betraege = summen(self.teil_quelle, ids)
            wartend = set(
                Zahlungskorrektur.objects.filter(
                    quelle=self.teil_quelle, objekt_id__in=ids, status=KorrekturStatus.OFFEN
                ).values_list("objekt_id", flat=True)
            )
            karte = {**karte, **{i: (betraege.get(i), i in wartend) for i in ids}}
            self._teil_karte = karte
        return karte[objekt.pk]

    def get_teil_bezahlt(self, objekt) -> str:
        return f"{self._nachschlagen(objekt)[0] or 0:.2f}"

    def get_korrektur_offen(self, objekt) -> bool:
        return self._nachschlagen(objekt)[1]

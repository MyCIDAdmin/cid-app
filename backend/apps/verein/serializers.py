from rest_framework import serializers

from apps.membres.models import StatutMembre
from apps.projets.models import StatutBewerbung

from .models import OrgaKnoten, OrgaPerson, OrgaStand
from .services import pruefe_eltern


class PersonSerializer(serializers.ModelSerializer):
    """Für die Verwaltung : Name und Bild immer, dazu der Stand der Zustimmung."""

    name = serializers.CharField(source="anzeigename", read_only=True)
    foto = serializers.SerializerMethodField()
    aktiv = serializers.SerializerMethodField()

    class Meta:
        model = OrgaPerson
        fields = [
            "id",
            "membre",
            "name",
            "foto",
            "sichtbarkeit",
            "mit_bild",
            "entschieden_am",
            "angefragt_am",
            "aktiv",
        ]
        read_only_fields = fields

    def get_foto(self, obj):
        return obj.foto.url if obj.foto else None

    def get_aktiv(self, obj) -> bool:
        return obj.membre is None or obj.membre.statut == StatutMembre.ACTIF


class AufgabenField(serializers.ListField):
    child = serializers.CharField(max_length=200, allow_blank=True)
    max_length = 20

    def to_internal_value(self, data):
        return [a.strip() for a in super().to_internal_value(data) if a.strip()]


class KnotenSerializer(serializers.ModelSerializer):
    aufgaben_de = AufgabenField(required=False, max_length=20)
    aufgaben_fr = AufgabenField(required=False, max_length=20)
    person_detail = PersonSerializer(source="person", read_only=True)
    vertretung_detail = PersonSerializer(source="vertretung", read_only=True)
    stelle_status = serializers.CharField(source="stelle.status", read_only=True, allow_null=True)
    angenommen = serializers.SerializerMethodField()

    class Meta:
        model = OrgaKnoten
        fields = [
            "id",
            "parent",
            "reihenfolge",
            "art",
            "titel_de",
            "titel_fr",
            "aufgaben_de",
            "aufgaben_fr",
            "person",
            "person_detail",
            "vertretung",
            "vertretung_detail",
            "amtszeit_von",
            "amtszeit_bis",
            "ausschreibung",
            "stelle",
            "stelle_status",
            "angenommen",
        ]
        read_only_fields = ["id", "reihenfolge", "stelle"]

    def get_angenommen(self, obj) -> list[dict]:
        """Angenommene Meldungen auf die Ausschreibung : Vorschlag für die Besetzung."""
        if obj.stelle_id is None:
            return []
        return [
            {"membre": str(b.membre_id), "name": f"{b.membre.prenom} {b.membre.nom}".strip()}
            for b in obj.stelle.bewerbungen.all()
            if b.status == StatutBewerbung.ANGENOMMEN
        ]

    def validate(self, daten):
        def wert(feld):
            return daten.get(feld, getattr(self.instance, feld, None))

        if "parent" in daten:
            pruefe_eltern(self.instance, daten["parent"])
        von, bis = wert("amtszeit_von"), wert("amtszeit_bis")
        if von and bis and bis < von:
            raise serializers.ValidationError(
                {"amtszeit_bis": "Das Ende liegt vor dem Beginn der Amtszeit."}
            )
        if wert("person") and wert("person") == wert("vertretung"):
            raise serializers.ValidationError(
                {"vertretung": "Eine Person kann sich nicht selbst vertreten."}
            )
        if wert("art") == OrgaKnoten.Art.FREI:
            # Eine freie Stelle hat keine Person und keine Amtszeit.
            daten.update(person=None, vertretung=None, amtszeit_von=None, amtszeit_bis=None)
            hat_stelle = self.instance is not None and self.instance.stelle_id
            if daten.get("ausschreibung") == OrgaKnoten.Ausschreibung.GESUCH and not hat_stelle:
                raise serializers.ValidationError(
                    {"ausschreibung": "Bitte zuerst „Stelle ausschreiben“ benutzen."}
                )
        return daten


class StandSerializer(serializers.ModelSerializer):
    von = serializers.SerializerMethodField()
    anzahl = serializers.SerializerMethodField()

    class Meta:
        model = OrgaStand
        fields = ["id", "nummer", "notiz", "veroeffentlicht_am", "von", "anzahl"]

    def get_von(self, obj) -> str:
        from apps.aktivitaet.services import name_von

        return name_von(obj.veroeffentlicht_von) if obj.veroeffentlicht_von else ""

    def get_anzahl(self, obj) -> int:
        return len(obj.daten)

import re

from rest_framework import serializers

from .models import TresorEintrag

# „v1.“ + Initialisierungsvektor + „.“ + Chiffrat (base64url). Klartext wird so schon an der Form
# erkannt und nie gespeichert.
VERPACKT = re.compile(r"^v1\.[A-Za-z0-9_-]{16}\.[A-Za-z0-9_-]{22,}$")
RSA = re.compile(r"^v1\.rsa\.[A-Za-z0-9_-]{512}$")  # RSA-3072 = 384 Byte
PRIVAT = re.compile(r"^v1\.pbkdf2\.\d{6,7}\.[A-Za-z0-9_-]{22}\.[A-Za-z0-9_-]{16}\.[A-Za-z0-9_-]+$")


class Muster(serializers.CharField):
    def __init__(self, muster, **kwargs):
        self.muster = muster
        super().__init__(trim_whitespace=False, **kwargs)

    def to_internal_value(self, data):
        wert = super().to_internal_value(data)
        if not self.muster.fullmatch(wert):
            raise serializers.ValidationError("Nicht verschlüsselt / Non chiffré.")
        return wert


def inhalt_feld(**kwargs):
    return Muster(VERPACKT, max_length=60_000, **kwargs)


class SchluesselpaarSerializer(serializers.Serializer):
    oeffentlicher_schluessel = serializers.RegexField(r"^[A-Za-z0-9_-]{512}$")
    privater_schluessel = Muster(PRIVAT, max_length=6000)


class NotfallSerializer(serializers.Serializer):
    notfall_schluessel = Muster(VERPACKT, max_length=200)
    notfall_hash = serializers.RegexField(r"^[0-9a-f]{64}$")
    code_ort = serializers.CharField(max_length=200)


class EinrichtenSerializer(SchluesselpaarSerializer, NotfallSerializer):
    tresor_schluessel = Muster(RSA)


class FreischaltenSerializer(serializers.Serializer):
    tresor_schluessel = Muster(RSA)
    version = serializers.IntegerField()
    oeffentlicher_schluessel = serializers.CharField(max_length=600)


class NachweisSerializer(serializers.Serializer):
    nachweis = serializers.RegexField(r"^[0-9a-f]{64}$")


class WiederherstellenSerializer(NachweisSerializer, SchluesselpaarSerializer):
    tresor_schluessel = Muster(RSA)
    version = serializers.IntegerField()


class RotationZugang(serializers.Serializer):
    id = serializers.UUIDField()
    tresor_schluessel = Muster(RSA)


class RotationEintrag(serializers.Serializer):
    id = serializers.UUIDField()
    revision = serializers.IntegerField()
    inhalt = inhalt_feld()


class RotationVerlauf(serializers.Serializer):
    id = serializers.IntegerField()
    inhalt = inhalt_feld()


class RotationSerializer(NotfallSerializer):
    version = serializers.IntegerField()
    entfernt = serializers.UUIDField(allow_null=True)
    zugaenge = RotationZugang(many=True)
    eintraege = RotationEintrag(many=True)
    verlauf = RotationVerlauf(many=True)


class EintragSerializer(serializers.ModelSerializer):
    """Ohne Inhalt : den gibt es nur einzeln und mit Protokoll (siehe views.EintragViewSet)."""

    class Meta:
        model = TresorEintrag
        fields = [
            "id",
            "titel",
            "kategorie",
            "revision",
            "passwort_geaendert_am",
            "ablauf_am",
            "verantwortlich",
            "vertretung",
            "zweiter_faktor",
            "uebergeben_am",
            "geloescht_am",
            "geaendert_am",
        ]


class EintragSchreibenSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField()
    inhalt = inhalt_feld()
    version = serializers.IntegerField(write_only=True)
    passwort_neu = serializers.BooleanField(write_only=True, default=False)

    class Meta:
        model = TresorEintrag
        fields = [
            "id",
            "titel",
            "kategorie",
            "inhalt",
            "version",
            "passwort_neu",
            "revision",
            "ablauf_am",
            "verantwortlich",
            "vertretung",
            "zweiter_faktor",
            "uebergeben_am",
        ]
        extra_kwargs = {"revision": {"required": False}}

"""API : Teilzahlungen und Zahlungskorrekturen (Ghazi, 30.12.2026).

  GET/POST teilzahlungen/                       ?quelle=…&objekt=… bzw. erfassen
  GET/POST korrekturen/                         ?status=offen, ?quelle=…&objekt=… bzw. beantragen
  POST     korrekturen/vorschau/                Folgen, ohne etwas zu ändern
  POST     korrekturen/<id>/genehmigen|ablehnen|zurueckziehen/"""

from decimal import Decimal

from django.utils import timezone
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.viewsets import GenericViewSet

from apps.rbac.models import NiveauAcces
from apps.rbac.services import has_admin_page_access

from . import korrekturen, teilzahlungen
from .models import HinweisQuelle, KorrekturAktion, KorrekturStatus, Teilzahlung, Zahlungskorrektur
from .zahlungshinweis_views import SEITE_JE_QUELLE

QUELLEN = [HinweisQuelle.COTISATION, HinweisQuelle.COMMANDE]


def _pruefe(user, quelle, niveau=NiveauAcces.LECTURE_ECRITURE):
    if not has_admin_page_access(user, SEITE_JE_QUELLE[quelle], required=niveau):
        raise PermissionDenied("Dafür fehlt dir das Recht.")


class _Ziel(serializers.Serializer):
    quelle = serializers.ChoiceField(choices=QUELLEN)
    objekt = serializers.UUIDField()


def _nicht_in_zukunft(wert):
    if wert and wert > timezone.localdate():
        raise serializers.ValidationError("Das Datum liegt in der Zukunft.")
    return wert


class TeilzahlungEingabe(_Ziel):
    betrag = serializers.DecimalField(max_digits=8, decimal_places=2, min_value=Decimal("0.01"))
    datum = serializers.DateField(validators=[_nicht_in_zukunft])
    mode_paiement = serializers.CharField(max_length=20)
    notiz = serializers.CharField(max_length=200, allow_blank=True, default="")

    def validate(self, attrs):
        if attrs["mode_paiement"] not in teilzahlungen.modes(attrs["quelle"]):
            raise serializers.ValidationError({"mode_paiement": "Unbekannte Zahlungsart."})
        return attrs


class TeilzahlungSerializer(serializers.ModelSerializer):
    erfasst_von_name = serializers.SerializerMethodField()

    class Meta:
        model = Teilzahlung
        fields = [
            "id",
            "betrag",
            "datum",
            "mode_paiement",
            "notiz",
            "erfasst_von_name",
            "created_at",
            "storniert_am",
        ]

    def get_erfasst_von_name(self, obj) -> str:
        return _name(obj.erfasst_von)


def _name(user) -> str:
    if user is None:
        return ""
    membre = getattr(user, "membre", None)
    return f"{membre.prenom} {membre.nom}" if membre else user.email


class TeilzahlungView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        ziel = _Ziel(data=request.query_params)
        ziel.is_valid(raise_exception=True)
        _pruefe(request.user, ziel.validated_data["quelle"], NiveauAcces.LECTURE)
        teile = Teilzahlung.objects.filter(
            quelle=ziel.validated_data["quelle"], objekt_id=ziel.validated_data["objekt"]
        ).select_related("erfasst_von__membre")
        return Response(TeilzahlungSerializer(teile, many=True).data)

    def post(self, request):
        daten = TeilzahlungEingabe(data=request.data)
        daten.is_valid(raise_exception=True)
        d = daten.validated_data
        _pruefe(request.user, d["quelle"])
        teil = teilzahlungen.erfassen(
            d["quelle"],
            d["objekt"],
            betrag=d["betrag"],
            datum=d["datum"],
            mode=d["mode_paiement"],
            notiz=d["notiz"],
            von=request.user,
        )
        return Response(TeilzahlungSerializer(teil).data, status=201)


class KorrekturEingabe(_Ziel):
    aktion = serializers.ChoiceField(choices=KorrekturAktion.choices)
    begruendung = serializers.CharField(max_length=1000, min_length=5)
    erhalten = serializers.DecimalField(
        max_digits=8, decimal_places=2, required=False, allow_null=True
    )
    neu_betrag = serializers.DecimalField(
        max_digits=8, decimal_places=2, min_value=Decimal("0.01"), required=False, allow_null=True
    )
    neu_datum = serializers.DateField(
        required=False, allow_null=True, validators=[_nicht_in_zukunft]
    )
    neu_mode = serializers.CharField(max_length=20, allow_blank=True, default="")
    teilzahlung = serializers.PrimaryKeyRelatedField(
        queryset=Teilzahlung.objects.all(), required=False, allow_null=True
    )


class VorschauEingabe(KorrekturEingabe):
    begruendung = serializers.CharField(max_length=1000, allow_blank=True, default="")


class KorrekturSerializer(serializers.ModelSerializer):
    membre_name = serializers.SerializerMethodField()
    beantragt_von_name = serializers.SerializerMethodField()
    entschieden_von_name = serializers.SerializerMethodField()
    folgen = serializers.SerializerMethodField()
    eigene = serializers.SerializerMethodField()
    darf_entscheiden = serializers.SerializerMethodField()
    teilzahlung_betrag = serializers.DecimalField(
        source="teilzahlung.betrag", max_digits=8, decimal_places=2, read_only=True, default=None
    )

    class Meta:
        model = Zahlungskorrektur
        fields = [
            "id",
            "quelle",
            "objekt_id",
            "membre_name",
            "bezeichnung",
            "aktion",
            "begruendung",
            "erhalten",
            "neu_betrag",
            "neu_datum",
            "neu_mode",
            "teilzahlung_betrag",
            "vorher",
            "folgen",
            "status",
            "beantragt_von_name",
            "created_at",
            "entschieden_von_name",
            "entschieden_am",
            "entscheidung_grund",
            "sofort",
            "eigene",
            "darf_entscheiden",
        ]

    def get_membre_name(self, k) -> str:
        return f"{k.membre.prenom} {k.membre.nom}"

    def get_beantragt_von_name(self, k) -> str:
        return _name(k.beantragt_von)

    def get_entschieden_von_name(self, k) -> str:
        return _name(k.entschieden_von)

    def get_folgen(self, k) -> list:
        return korrekturen.aktuelle_folgen(k)

    def get_eigene(self, k) -> bool:
        return k.beantragt_von_id == self.context["user"].pk

    def get_darf_entscheiden(self, k) -> bool:
        return (
            k.status == KorrekturStatus.OFFEN
            and not self.get_eigene(k)
            and self.context["genehmigen"]
        )


class KorrekturViewSet(GenericViewSet):
    permission_classes = [IsAuthenticated]
    serializer_class = KorrekturSerializer
    queryset = Zahlungskorrektur.objects.select_related(
        "membre", "beantragt_von__membre", "entschieden_von__membre", "teilzahlung"
    )

    def _quellen(self) -> list[str]:
        user = self.request.user
        if has_admin_page_access(user, korrekturen.SEITE_GENEHMIGEN):
            return QUELLEN
        return [q for q in QUELLEN if has_admin_page_access(user, SEITE_JE_QUELLE[q])]

    def get_queryset(self):
        return super().get_queryset().filter(quelle__in=self._quellen())

    def _antwort(self, daten, *, many=False, status=200):
        user = self.request.user
        kontext = {"user": user, "genehmigen": korrekturen.darf_genehmigen(user)}
        return Response(KorrekturSerializer(daten, many=many, context=kontext).data, status=status)

    def list(self, request):
        if not self._quellen():
            raise PermissionDenied("Dafür fehlt dir das Recht.")
        qs = self.get_queryset()
        if request.query_params.get("status") == KorrekturStatus.OFFEN:
            qs = qs.filter(status=KorrekturStatus.OFFEN)
        if request.query_params.get("objekt"):
            ziel = _Ziel(data=request.query_params)
            ziel.is_valid(raise_exception=True)
            qs = qs.filter(
                quelle=ziel.validated_data["quelle"], objekt_id=ziel.validated_data["objekt"]
            )
        return self._antwort(qs[:100], many=True)

    def _daten(self, request, klasse):
        eingabe = klasse(data=request.data)
        eingabe.is_valid(raise_exception=True)
        d = dict(eingabe.validated_data)
        quelle, objekt = d.pop("quelle"), d.pop("objekt")
        _pruefe(request.user, quelle)
        return quelle, objekt, d

    def create(self, request):
        quelle, objekt, d = self._daten(request, KorrekturEingabe)
        return self._antwort(korrekturen.beantragen(quelle, objekt, d, request.user), status=201)

    @action(detail=False, methods=["post"])
    def vorschau(self, request):
        quelle, objekt, d = self._daten(request, VorschauEingabe)
        return Response({"folgen": korrekturen.vorschau(quelle, objekt, d)})

    @action(detail=True, methods=["post"])
    def genehmigen(self, request, pk=None):
        return self._antwort(korrekturen.genehmigen(self.get_object(), request.user))

    @action(detail=True, methods=["post"])
    def ablehnen(self, request, pk=None):
        grund = request.data.get("grund", "")
        return self._antwort(
            korrekturen.ablehnen(
                self.get_object(), request.user, grund if isinstance(grund, str) else ""
            )
        )

    @action(detail=True, methods=["post"])
    def zurueckziehen(self, request, pk=None):
        return self._antwort(korrekturen.zurueckziehen(self.get_object(), request.user))

"""API : Erinnerungsregeln, Zahlungshinweise von Hand, Bank- und PayPal-Daten (2026-12-28).

  GET/PATCH erinnerungsregeln/[<art>/]        Seite page_cotisations_relances
  GET/POST  zahlungshinweise/                 Protokoll bzw. Senden (je Quelle eigene Seite)
  GET       zahlungsdaten/                    IBAN, PayPal-Adresse für alle Angemeldeten
  GET/PATCH zahlungsverbindung/               Finanzdirektor liest, nur App-Administrator ändert
  POST/DELETE zahlungsverbindung/qr/<bank|paypal>/ QR-Bild, nur App-Administrator
  POST      zahlungsverbindung/paypal-testen/ nur App-Administrator
Die Zahlungsverbindung steht bewusst nicht in der Rollenmatrix : wer die IBAN ändern kann, kann
Zahlungen umleiten."""

from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.mixins import ListModelMixin, UpdateModelMixin
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.viewsets import GenericViewSet

from apps.accounts.models import ROLE_LEVELS, Role
from apps.accounts.services import log_audit_event, users_role_at_least
from apps.communaute.validators import valider_et_reencoder_photo
from apps.notifications.models import TypeNotification
from apps.notifications.services import notifier
from apps.rbac.models import NiveauAcces
from apps.rbac.permissions import page_admin_permission
from apps.rbac.services import has_admin_page_access

from .gateways import GatewayError, teste_paypal_zugang
from .models import ErinnerungsRegel, HinweisQuelle, Zahlungshinweis, Zahlungsverbindung
from .zahlungshinweise import sende_von_hand
from .zahlungsverbindung import (
    ZahlungsverbindungPermission,
    iban_gruppiert,
    iban_gueltig,
    normalisiere_iban,
    paypal_zugang,
    secret_lesbar,
)

MAX_AUSWAHL = 100
SEITE_JE_QUELLE = {
    HinweisQuelle.COTISATION: "page_cotisations_attente",
    HinweisQuelle.COMMANDE: "page_zahlung_versand",
    HinweisQuelle.TIPPSPIEL: "page_zahlung_versand",
}


class ErinnerungsRegelSerializer(serializers.ModelSerializer):
    tage_vor = serializers.ListField(
        child=serializers.IntegerField(min_value=0, max_value=365), max_length=6, required=False
    )
    tage_nach = serializers.ListField(
        child=serializers.IntegerField(min_value=1, max_value=365), max_length=6, required=False
    )

    class Meta:
        model = ErinnerungsRegel
        fields = ["art", "aktiv", "faellig_tage", "tage_vor", "tage_nach", "updated_at"]
        read_only_fields = ["art", "updated_at"]

    def validate_tage_vor(self, wert):
        return sorted(set(wert), reverse=True)

    def validate_tage_nach(self, wert):
        return sorted(set(wert))

    def validate(self, attrs):
        def neu(feld):
            return attrs.get(feld, getattr(self.instance, feld))

        if neu("aktiv") and not neu("tage_vor") and not neu("tage_nach"):
            raise serializers.ValidationError(
                {"aktiv": "Bitte mindestens eine Erinnerung vor oder nach der Fälligkeit angeben."}
            )
        return attrs


class ErinnerungsRegelViewSet(ListModelMixin, UpdateModelMixin, GenericViewSet):
    http_method_names = ["get", "patch", "head", "options"]
    permission_classes = [page_admin_permission("page_cotisations_relances")]
    serializer_class = ErinnerungsRegelSerializer
    queryset = ErinnerungsRegel.objects.all()
    pagination_class = None
    lookup_field = "art"

    def perform_update(self, serializer):
        serializer.save(modifie_par=getattr(self.request.user, "membre", None))


class SendenSerializer(serializers.Serializer):
    quelle = serializers.ChoiceField(choices=HinweisQuelle.choices)
    objekte = serializers.ListField(
        child=serializers.UUIDField(), min_length=1, max_length=MAX_AUSWAHL
    )
    nachricht = serializers.CharField(max_length=1000, allow_blank=True, default="")


class ZahlungshinweisSerializer(serializers.ModelSerializer):
    gesendet_von_name = serializers.SerializerMethodField()

    class Meta:
        model = Zahlungshinweis
        fields = [
            "id",
            "objekt_id",
            "automatisch",
            "tage_offset",
            "nachricht",
            "in_app",
            "mail_status",
            "gesendet_am",
            "gesendet_von_name",
        ]

    def get_gesendet_von_name(self, obj) -> str:
        return f"{obj.gesendet_von.prenom} {obj.gesendet_von.nom}" if obj.gesendet_von else ""


class ZahlungshinweisView(APIView):
    permission_classes = [IsAuthenticated]

    def _pruefe(self, request, quelle, niveau):
        if not has_admin_page_access(request.user, SEITE_JE_QUELLE[quelle], required=niveau):
            raise PermissionDenied("Dafür fehlt dir das Recht.")

    def get(self, request):
        """?quelle=…&objekte=<id>,<id> : die letzten Hinweise zu diesen Zahlungen."""
        daten = SendenSerializer(
            data={
                "quelle": request.query_params.get("quelle"),
                "objekte": [o for o in request.query_params.get("objekte", "").split(",") if o],
            }
        )
        daten.is_valid(raise_exception=True)
        quelle = daten.validated_data["quelle"]
        self._pruefe(request, quelle, NiveauAcces.LECTURE)
        hinweise = Zahlungshinweis.objects.filter(
            quelle=quelle, objekt_id__in=daten.validated_data["objekte"]
        ).select_related("gesendet_von")[:300]
        return Response(ZahlungshinweisSerializer(hinweise, many=True).data)

    def post(self, request):
        daten = SendenSerializer(data=request.data)
        daten.is_valid(raise_exception=True)
        quelle = daten.validated_data["quelle"]
        self._pruefe(request, quelle, NiveauAcces.LECTURE_ECRITURE)
        ergebnis = sende_von_hand(
            quelle,
            list(dict.fromkeys(daten.validated_data["objekte"])),
            nachricht=daten.validated_data["nachricht"].strip(),
            von=getattr(request.user, "membre", None),
        )
        return Response({"ergebnis": ergebnis})


# --- Bank- und PayPal-Daten -------------------------------------------------------------------


def _bild_url(bild) -> str:
    return bild.url if bild else ""


def _bild_entfernen(verbindung, feld) -> None:
    if getattr(verbindung, feld):
        getattr(verbindung, feld).delete(save=False)
        setattr(verbindung, feld, None)


class ZahlungsverbindungSerializer(serializers.ModelSerializer):
    # Das Secret wird nur entgegengenommen. Leer lassen = unverändert ; löschen über das Flag.
    paypal_client_secret = serializers.CharField(
        write_only=True, required=False, allow_blank=True, max_length=300
    )
    paypal_secret_loeschen = serializers.BooleanField(write_only=True, required=False)
    paypal_secret_gesetzt = serializers.SerializerMethodField()
    paypal_quelle = serializers.SerializerMethodField()
    qr_bank_url = serializers.SerializerMethodField()
    qr_paypal_url = serializers.SerializerMethodField()

    class Meta:
        model = Zahlungsverbindung
        fields = [
            "kontoinhaber",
            "iban",
            "bic",
            "bank",
            "paypal_email",
            "paypal_hinweis_de",
            "paypal_hinweis_fr",
            "paypal_modus",
            "paypal_client_id",
            "paypal_client_secret",
            "paypal_secret_loeschen",
            "paypal_secret_gesetzt",
            "paypal_webhook_id",
            "paypal_quelle",
            "qr_bank_url",
            "qr_paypal_url",
            "updated_at",
        ]
        read_only_fields = ["updated_at"]
        # Eingabe mit Leerzeichen erlauben ; geprüft wird die Fassung ohne.
        extra_kwargs = {"iban": {"max_length": 50}}

    def get_qr_bank_url(self, obj) -> str:
        return _bild_url(obj.qr_bank)

    def get_qr_paypal_url(self, obj) -> str:
        return _bild_url(obj.qr_paypal)

    def get_paypal_secret_gesetzt(self, obj) -> bool:
        return secret_lesbar(obj.paypal_client_secret)

    def get_paypal_quelle(self, obj) -> str:
        return paypal_zugang().quelle

    def validate_iban(self, wert):
        iban = normalisiere_iban(wert)
        if iban and not iban_gueltig(iban):
            raise serializers.ValidationError(
                "Diese IBAN ist nicht gültig. Bitte Länge und Ziffern mit dem Kontoauszug prüfen."
            )
        return iban

    def validate_bic(self, wert):
        bic = normalisiere_iban(wert)
        if bic and not (len(bic) in (8, 11) and bic.isalnum() and bic[:4].isalpha()):
            raise serializers.ValidationError("Der BIC hat 8 oder 11 Zeichen.")
        return bic

    def update(self, instance, validated_data):
        loeschen = validated_data.pop("paypal_secret_loeschen", False)
        secret = validated_data.pop("paypal_client_secret", "").strip()
        if secret:
            instance.paypal_client_secret = secret
        elif loeschen:
            instance.paypal_client_secret = ""
        # Das QR-Bild gehört zum alten Konto : nicht stehen lassen.
        for feld, qr in (("iban", "qr_bank"), ("paypal_email", "qr_paypal")):
            if feld in validated_data and validated_data[feld] != getattr(instance, feld):
                _bild_entfernen(instance, qr)
        return super().update(instance, validated_data)


def melde_aenderung(urheber):
    """Alle Finanz- und Admin-Konten erfahren davon, auch wer selbst geändert hat : so fällt
    eine Änderung über ein übernommenes Konto auf."""
    membre = getattr(urheber, "membre", None)
    name = f"{membre.prenom} {membre.nom}" if membre else urheber.email
    for konto in users_role_at_least(ROLE_LEVELS[Role.DIR_FINANCIER]):
        fr = getattr(konto, "langue_preferee", "") == "fr"
        notifier(
            konto,
            TypeNotification.ZAHLUNGSVERBINDUNG,
            titre=(
                "Coordonnées de paiement modifiées" if fr else "Zahlungsdaten des Vereins geändert"
            ),
            message=(
                f"{name} a modifié les données bancaires ou PayPal. Merci de vérifier."
                if fr
                else f"{name} hat die Bank- oder PayPal-Daten geändert. Bitte prüfen."
            ),
            lien="/admin/zahlungsverbindungen",
        )


class ZahlungsverbindungView(APIView):
    permission_classes = [ZahlungsverbindungPermission]

    def get(self, request):
        return Response(ZahlungsverbindungSerializer(Zahlungsverbindung.get_solo()).data)

    def patch(self, request):
        verbindung = Zahlungsverbindung.get_solo()
        serializer = ZahlungsverbindungSerializer(verbindung, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        geaendert = sorted(
            feld
            for feld, wert in serializer.validated_data.items()
            if (feld == "paypal_client_secret" and wert)
            or (feld == "paypal_secret_loeschen" and wert)
            or (
                feld not in ("paypal_client_secret", "paypal_secret_loeschen")
                and getattr(verbindung, feld) != wert
            )
        )
        if geaendert:
            serializer.save(modifie_par=request.user)
            # Nur die Feldnamen, nie Werte.
            log_audit_event("zahlungsverbindung_geaendert", user=request.user, felder=geaendert)
            melde_aenderung(request.user)
        return Response(ZahlungsverbindungSerializer(Zahlungsverbindung.get_solo()).data)


class QrBildSerializer(serializers.Serializer):
    bild = serializers.ImageField()

    def validate_bild(self, bild):
        return valider_et_reencoder_photo(bild)


class QrBildView(APIView):
    """QR-Bild fürs Bankkonto oder PayPal hochladen (ersetzt das vorhandene) bzw. entfernen."""

    permission_classes = [ZahlungsverbindungPermission]
    http_method_names = ["post", "delete", "options"]

    def post(self, request, art):
        daten = QrBildSerializer(data=request.data)
        daten.is_valid(raise_exception=True)
        return self._setzen(request, f"qr_{art}", daten.validated_data["bild"])

    def delete(self, request, art):
        return self._setzen(request, f"qr_{art}", None)

    @staticmethod
    def _setzen(request, feld, bild):
        verbindung = Zahlungsverbindung.get_solo()
        if bild is not None or getattr(verbindung, feld):
            _bild_entfernen(verbindung, feld)
            setattr(verbindung, feld, bild)
            verbindung.modifie_par = request.user
            verbindung.save(update_fields=[feld, "modifie_par", "updated_at"])
            log_audit_event("zahlungsverbindung_geaendert", user=request.user, felder=[feld])
            melde_aenderung(request.user)
        return Response(ZahlungsverbindungSerializer(verbindung).data)


class PayPalTestView(APIView):
    permission_classes = [ZahlungsverbindungPermission]

    def post(self, request):
        zugang = paypal_zugang()
        try:
            teste_paypal_zugang()
        except GatewayError as exc:
            return Response({"ok": False, "modus": zugang.modus, "fehler": str(exc)})
        return Response({"ok": True, "modus": zugang.modus, "fehler": ""})


class ZahlungsdatenView(APIView):
    """Nur was Mitglieder zum Bezahlen brauchen ; keine Zugangsdaten."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        v = Zahlungsverbindung.get_solo()
        return Response(
            {
                "kontoinhaber": v.kontoinhaber,
                "iban": iban_gruppiert(v.iban),
                "bic": v.bic,
                "bank": v.bank,
                "paypal_email": v.paypal_email,
                "paypal_hinweis_de": v.paypal_hinweis_de,
                "paypal_hinweis_fr": v.paypal_hinweis_fr,
                "qr_bank_url": _bild_url(v.qr_bank),
                "qr_paypal_url": _bild_url(v.qr_paypal),
            }
        )

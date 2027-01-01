"""Tresor — API unter /api/v1/tresor/. Alles nur für App-Administratoren ; außer Status, Antrag und
Wiederherstellung zusätzlich nur mit Freischaltung.

  GET    status/                       eingerichtet ? eigener Zugang, Zustand des Notfallzugangs
  POST   einrichten/                   einmalig
  POST   zugang/                       Zugang beantragen (auch neu, wenn das Passwort fehlt)
  PUT    zugang/                       eigenes Tresor-Passwort ändern
  GET    zugaenge/                     wer Zugriff hat oder wartet
  POST   zugaenge/<id>/freischalten/
  DELETE zugaenge/<id>/                offenen Antrag ablehnen
  GET    zugaenge/<id>/bekannt/        Passwörter, die die Person kennt
  POST   rotieren/                     neuer Tresorschlüssel, dabei Zugang entziehen
  GET    alles/?zweck=                 alle Inhalte : pruefung, notfallkopie, rotieren
  POST   wiederherstellen/             mit dem Code : erst Nachweis, dann neuer Zugang
  POST   notfall/                      Kopie erstellt / Aufbewahrungsort geprüft
  GET    uebergabe/                    Übergabeliste als PDF, ohne Passwörter
  ...    eintraege/
"""

from django.db import IntegrityError, transaction
from django.http import HttpResponse
from django.template.loader import render_to_string
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.generics import get_object_or_404
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from apps.accounts.permissions import IsSuperAdmin
from apps.aktivitaet.services import name_von

from . import serializers as s
from . import services
from .models import Tresor, TresorEintrag, TresorVerlauf, TresorZugang
from .services import melden, protokoll


class MitZugang(IsSuperAdmin):
    message = "Kein Zugriff auf den Tresor / Pas d'accès au coffre."

    def has_permission(self, request, view):
        return super().has_permission(request, view) and services.hat_zugang(request.user)


class OhneSpeicher:
    """Antworten nie zwischenspeichern."""

    def finalize_response(self, request, response, *args, **kwargs):
        antwort = super().finalize_response(request, response, *args, **kwargs)
        antwort["Cache-Control"] = "no-store"
        return antwort


class CodeThrottle(UserRateThrottle):
    scope = "tresor_code"
    rate = "10/hour"


def _daten(klasse, request):
    eingabe = klasse(data=request.data)
    eingabe.is_valid(raise_exception=True)
    return eingabe.validated_data


class StatusView(OhneSpeicher, APIView):
    permission_classes = [IsSuperAdmin]

    def get(self, request):
        tresor = Tresor.objects.filter(pk=1).first()
        zugang = TresorZugang.objects.filter(user=request.user).first()
        frei = services.hat_zugang(request.user)
        return Response(
            {
                "eingerichtet": tresor is not None,
                "version": tresor.version if tresor else 0,
                "zugang": zugang
                and {
                    "id": str(zugang.pk),
                    "freigeschaltet": frei,
                    "oeffentlicher_schluessel": zugang.oeffentlicher_schluessel,
                    "privater_schluessel": zugang.privater_schluessel,
                    "tresor_schluessel": zugang.tresor_schluessel,
                },
                "notfall": (
                    {
                        "schluessel": tresor.notfall_schluessel,
                        "code_ort": tresor.code_ort,
                        "code_geprueft_am": tresor.code_geprueft_am,
                        "kopie_am": tresor.notfallkopie_am,
                        "kopie_veraltet": services.kopie_veraltet(tresor),
                    }
                    if tresor and frei
                    else None
                ),
            }
        )


class EinrichtenView(OhneSpeicher, APIView):
    permission_classes = [IsSuperAdmin]

    def post(self, request):
        d = _daten(s.EinrichtenSerializer, request)
        jetzt = timezone.now()
        try:
            with transaction.atomic():
                Tresor.objects.create(
                    pk=1,
                    notfall_schluessel=d["notfall_schluessel"],
                    notfall_hash=d["notfall_hash"],
                    code_ort=d["code_ort"],
                    code_geprueft_am=jetzt,
                    inhalt_geaendert_am=jetzt,
                )
                TresorZugang.objects.create(
                    user=request.user,
                    oeffentlicher_schluessel=d["oeffentlicher_schluessel"],
                    privater_schluessel=d["privater_schluessel"],
                    tresor_schluessel=d["tresor_schluessel"],
                    freigeschaltet_am=jetzt,
                    freigeschaltet_von=request.user,
                )
        except IntegrityError as exc:
            raise services.Veraltet() from exc
        protokoll(request, "eingerichtet")
        name = name_von(request.user)
        melden(
            ("Tresor eingerichtet", f"{name} hat den Tresor für Vereinszugänge eingerichtet."),
            ("Coffre configuré", f"{name} a configuré le coffre des accès de l'association."),
            ohne=request.user,
            alle_admins=True,
        )
        return Response(status=201)


class ZugangView(OhneSpeicher, APIView):
    permission_classes = [IsSuperAdmin]

    def post(self, request):
        """Antrag. Wer schon Zugang hat und neu beantragt (Passwort vergessen), wartet wieder."""
        d = _daten(s.SchluesselpaarSerializer, request)
        with transaction.atomic():
            services.tresor_gesperrt()
            if (
                services.hat_zugang(request.user)
                and not services.zugaenge_aktiv().exclude(user=request.user).exists()
            ):
                raise ValidationError(
                    "Du bist die einzige Person mit Zugriff. Nutze den Wiederherstellungscode. / "
                    "Vous êtes la seule personne ayant accès. Utilisez le code de récupération."
                )
            TresorZugang.objects.update_or_create(
                user=request.user,
                defaults={
                    **d,
                    "tresor_schluessel": "",
                    "freigeschaltet_am": None,
                    "freigeschaltet_von": None,
                },
            )
        protokoll(request, "zugang_beantragt")
        name = name_von(request.user)
        melden(
            ("Zugriff auf den Tresor beantragt", f"{name} möchte Zugriff auf den Tresor."),
            ("Demande d'accès au coffre", f"{name} demande l'accès au coffre."),
            ohne=request.user,
        )
        return Response(status=201)

    def put(self, request):
        d = _daten(s.SchluesselpaarSerializer, request)
        # Nur der private Schlüssel wird neu verschlüsselt, das Schlüsselpaar bleibt.
        anzahl = TresorZugang.objects.filter(
            user=request.user, oeffentlicher_schluessel=d["oeffentlicher_schluessel"]
        ).update(privater_schluessel=d["privater_schluessel"])
        if not anzahl:
            raise services.Veraltet()
        protokoll(request, "passwort_geaendert")
        return Response(status=204)


class ZugaengeViewSet(OhneSpeicher, viewsets.ViewSet):
    permission_classes = [MitZugang]

    def list(self, request):
        aktiv = set(services.zugaenge_aktiv().values_list("pk", flat=True))
        return Response(
            [
                {
                    "id": str(z.pk),
                    "name": name_von(z.user),
                    "email": z.user.email,
                    "ich": z.user_id == request.user.pk,
                    "freigeschaltet": bool(z.tresor_schluessel),
                    # Freigeschaltet, aber nicht mehr App-Administrator oder Konto inaktiv.
                    "ohne_recht": bool(z.tresor_schluessel) and z.pk not in aktiv,
                    "oeffentlicher_schluessel": z.oeffentlicher_schluessel,
                    "beantragt_am": z.beantragt_am,
                    "freigeschaltet_am": z.freigeschaltet_am,
                    "freigeschaltet_von": z.freigeschaltet_von and name_von(z.freigeschaltet_von),
                }
                for z in TresorZugang.objects.select_related(
                    "user__membre", "freigeschaltet_von__membre"
                )
            ]
        )

    @action(detail=True, methods=["post"])
    def freischalten(self, request, pk=None):
        d = _daten(s.FreischaltenSerializer, request)
        with transaction.atomic():
            services.tresor_gesperrt(d["version"])
            z = get_object_or_404(TresorZugang.objects.select_for_update(of=("self",)), pk=pk)
            # Hat die Person inzwischen neu beantragt, passt der verpackte Schlüssel nicht mehr.
            if (
                z.tresor_schluessel
                or z.oeffentlicher_schluessel != d["oeffentlicher_schluessel"]
                or not (z.user.is_active and z.user.role == "super_admin")
            ):
                raise services.Veraltet()
            z.tresor_schluessel = d["tresor_schluessel"]
            z.freigeschaltet_am = timezone.now()
            z.freigeschaltet_von = request.user
            z.save()
        protokoll(request, "zugang_erteilt", konto=str(z.user_id))
        von, an = name_von(request.user), name_von(z.user)
        melden(
            ("Neuer Zugriff auf den Tresor", f"{von} hat {an} für den Tresor freigeschaltet."),
            ("Nouvel accès au coffre", f"{von} a donné à {an} l'accès au coffre."),
            ohne=request.user,
        )
        return Response(status=204)

    def destroy(self, request, pk=None):
        z = get_object_or_404(TresorZugang, pk=pk)
        if z.tresor_schluessel:  # Entzug nur mit neuem Schlüssel, siehe RotierenView
            raise PermissionDenied()
        konto = str(z.user_id)
        z.delete()
        protokoll(request, "antrag_abgelehnt", konto=konto)
        return Response(status=204)

    @action(detail=True, methods=["get"])
    def bekannt(self, request, pk=None):
        z = get_object_or_404(TresorZugang, pk=pk)
        return Response(s.EintragSerializer(services.bekannte_eintraege(z.user), many=True).data)


class RotierenView(OhneSpeicher, APIView):
    permission_classes = [MitZugang]

    def post(self, request):
        d = _daten(s.RotationSerializer, request)
        if d["entfernt"] and d["entfernt"] == request.user.tresor_zugang.pk:
            raise ValidationError("Den eigenen Zugriff kann nur eine andere Person entziehen.")
        entfernt = services.rotieren(d)
        protokoll(
            request,
            "zugang_entzogen" if entfernt else "schluessel_erneuert",
            **({"konto": str(entfernt.user_id)} if entfernt else {}),
        )
        name = name_von(request.user)
        if entfernt:
            an = name_von(entfernt.user)
            de = (
                "Zugriff auf den Tresor entzogen",
                f"{name} hat {an} den Zugriff entzogen. Es gilt ein neuer Wiederherstellungscode.",
            )
            fr = (
                "Accès au coffre retiré",
                f"{name} a retiré l'accès à {an}. Un nouveau code de récupération est valable.",
            )
        else:
            de = (
                "Neuer Wiederherstellungscode für den Tresor",
                f"{name} hat Schlüssel und Code erneuert. Der alte Code gilt nicht mehr.",
            )
            fr = (
                "Nouveau code de récupération du coffre",
                f"{name} a renouvelé la clé et le code. L'ancien code n'est plus valable.",
            )
        melden(de, fr, ohne=request.user)
        return Response({"version": Tresor.objects.get(pk=1).version})


class AllesView(OhneSpeicher, APIView):
    """Alle Inhalte auf einmal ; jeder Abruf zählt für jeden Eintrag als gesehen."""

    permission_classes = [MitZugang]
    ZWECKE = ("pruefung", "notfallkopie", "rotieren")

    def get(self, request):
        zweck = request.query_params.get("zweck")
        if zweck not in self.ZWECKE:
            raise ValidationError({"zweck": "Unbekannt / Inconnu."})
        with transaction.atomic():
            tresor = services.tresor_gesperrt()
            eintraege = list(
                TresorEintrag.objects.all()
                if zweck == "rotieren"
                else TresorEintrag.objects.filter(geloescht_am__isnull=True)
            )
            verlauf = list(TresorVerlauf.objects.all()) if zweck == "rotieren" else []
        services.gelesen(request.user, eintraege)
        protokoll(request, f"alles_{zweck}", anzahl=len(eintraege))
        if zweck == "notfallkopie":
            name = name_von(request.user)
            melden(
                ("Notfallkopie des Tresors erstellt", f"{name} hat eine Notfallkopie erstellt."),
                ("Copie de secours du coffre créée", f"{name} a créé une copie de secours."),
                ohne=request.user,
            )
        return Response(
            {
                "version": tresor.version,
                "stand": tresor.inhalt_geaendert_am,
                "notfall_schluessel": tresor.notfall_schluessel,
                "eintraege": [
                    {**s.EintragSerializer(e).data, "inhalt": e.inhalt} for e in eintraege
                ],
                "verlauf": [
                    {"id": v.pk, "eintrag": str(v.eintrag_id), "inhalt": v.inhalt} for v in verlauf
                ],
            }
        )


class WiederherstellenView(OhneSpeicher, APIView):
    permission_classes = [IsSuperAdmin]
    throttle_classes = [CodeThrottle]

    def post(self, request):
        """Nur Nachweis → verpackter Tresorschlüssel ; mit Schlüsselpaar → neuer Zugang."""
        fertig = "tresor_schluessel" in request.data
        d = _daten(s.WiederherstellenSerializer if fertig else s.NachweisSerializer, request)
        with transaction.atomic():
            tresor = services.tresor_gesperrt(d.get("version"))
            gueltig = services.nachweis_gueltig(tresor, d["nachweis"])
            if gueltig and fertig:
                TresorZugang.objects.update_or_create(
                    user=request.user,
                    defaults={
                        "oeffentlicher_schluessel": d["oeffentlicher_schluessel"],
                        "privater_schluessel": d["privater_schluessel"],
                        "tresor_schluessel": d["tresor_schluessel"],
                        "freigeschaltet_am": timezone.now(),
                        "freigeschaltet_von": request.user,
                    },
                )
        if not gueltig:
            protokoll(request, "code_falsch")
            raise ValidationError("Der Code ist falsch / Le code est incorrect.")
        if not fertig:
            return Response(
                {"notfall_schluessel": tresor.notfall_schluessel, "version": tresor.version}
            )
        protokoll(request, "wiederhergestellt")
        name = name_von(request.user)
        melden(
            (
                "Tresor mit dem Code geöffnet",
                f"{name} hat mit dem Wiederherstellungscode Zugriff bekommen. "
                "War das nicht abgesprochen, entzieht den Zugriff sofort.",
            ),
            (
                "Coffre ouvert avec le code",
                f"{name} a obtenu l'accès avec le code de récupération. "
                "Si ce n'était pas convenu, retirez l'accès immédiatement.",
            ),
            ohne=request.user,
            alle_admins=True,
        )
        return Response(status=201)


class NotfallView(OhneSpeicher, APIView):
    permission_classes = [MitZugang]

    def post(self, request):
        with transaction.atomic():
            tresor = services.tresor_gesperrt()
            if "code_ort" in request.data:
                ort = str(request.data["code_ort"]).strip()
                if not ort or len(ort) > 200:
                    raise ValidationError({"code_ort": "1–200 Zeichen / caractères."})
                tresor.code_ort = ort
                tresor.code_geprueft_am = timezone.now()
                aktion = "code_ort_geprueft"
            else:
                # Gilt für den Stand, den die Kopie enthält, nicht für spätere Änderungen.
                if str(request.data.get("version")) != str(tresor.version):
                    raise services.Veraltet()
                stand = s.serializers.DateTimeField().to_internal_value(request.data.get("stand"))
                tresor.notfallkopie_am = min(stand, timezone.now())
                aktion = "notfallkopie_gespeichert"
            tresor.save()
        protokoll(request, aktion)
        return Response(status=204)


class UebergabeView(OhneSpeicher, APIView):
    permission_classes = [MitZugang]

    def get(self, request):
        from weasyprint import HTML

        fr = request.query_params.get("sprache") == "fr"
        html = render_to_string(
            "tresor/uebergabe.html",
            {
                "fr": fr,
                "eintraege": TresorEintrag.objects.filter(geloescht_am__isnull=True),
                "heute": timezone.localdate(),
            },
        )
        protokoll(request, "uebergabeliste")
        antwort = HttpResponse(HTML(string=html).write_pdf(), content_type="application/pdf")
        antwort["Content-Disposition"] = 'attachment; filename="MyCID-Uebergabeliste.pdf"'
        return antwort


class EintragViewSet(OhneSpeicher, viewsets.ModelViewSet):
    permission_classes = [MitZugang]
    http_method_names = ["get", "post", "put", "delete"]
    pagination_class = None
    queryset = TresorEintrag.objects.all()
    serializer_class = s.EintragSerializer

    def retrieve(self, request, *args, **kwargs):
        e = self.get_object()
        services.gelesen(request.user, [e])
        protokoll(request, "eintrag_geoeffnet", titel=e.titel)
        return Response({**s.EintragSerializer(e).data, "inhalt": e.inhalt})

    def create(self, request, *args, **kwargs):
        d = dict(_daten(s.EintragSchreibenSerializer, request))
        d.pop("revision", None)
        passwort_neu = d.pop("passwort_neu")
        try:
            with transaction.atomic():
                tresor = services.tresor_gesperrt(d.pop("version"))
                e = TresorEintrag.objects.create(
                    **d,
                    passwort_geaendert_am=timezone.now() if passwort_neu else None,
                    geaendert_von=request.user,
                )
                services.geaendert(tresor)
        except IntegrityError as exc:
            raise services.Veraltet() from exc
        services.gelesen(request.user, [e])
        protokoll(request, "eintrag_angelegt", titel=e.titel)
        return Response(s.EintragSerializer(e).data, status=201)

    def update(self, request, *args, **kwargs):
        d = dict(_daten(s.EintragSchreibenSerializer, request))
        with transaction.atomic():
            tresor = services.tresor_gesperrt(d.pop("version"))
            e = get_object_or_404(
                TresorEintrag.objects.select_for_update(of=("self",)), pk=self.kwargs["pk"]
            )
            if d.pop("id") != e.pk or d.pop("revision", None) != e.revision or e.geloescht_am:
                raise services.Veraltet()
            if d.pop("passwort_neu"):
                e.passwort_geaendert_am = timezone.now()
            if d["inhalt"] != e.inhalt:
                TresorVerlauf.objects.create(eintrag=e, inhalt=e.inhalt, ersetzt_von=request.user)
                alt = e.verlauf.values_list("pk", flat=True)[services.VERLAUF_MAX :]
                TresorVerlauf.objects.filter(pk__in=list(alt)).delete()
            for feld, wert in d.items():
                setattr(e, feld, wert)
            e.revision += 1
            e.geaendert_von = request.user
            e.save()
            services.geaendert(tresor)
        services.gelesen(request.user, [e])
        protokoll(request, "eintrag_geaendert", titel=e.titel)
        return Response(s.EintragSerializer(e).data)

    def _papierkorb(self, request, zeitpunkt, aktion):
        with transaction.atomic():
            tresor = services.tresor_gesperrt()
            e = self.get_object()
            e.geloescht_am = zeitpunkt
            e.geaendert_von = request.user
            e.save(update_fields=["geloescht_am", "geaendert_von", "geaendert_am"])
            services.geaendert(tresor)
        protokoll(request, aktion, titel=e.titel)
        return Response(status=204)

    def destroy(self, request, *args, **kwargs):
        return self._papierkorb(request, timezone.now(), "eintrag_geloescht")

    @action(detail=True, methods=["post"])
    def zurueckholen(self, request, pk=None):
        return self._papierkorb(request, None, "eintrag_zurueckgeholt")

    @action(detail=True, methods=["get"])
    def verlauf(self, request, pk=None):
        e = self.get_object()
        protokoll(request, "verlauf_geoeffnet", titel=e.titel)
        return Response(
            [
                {
                    "id": v.pk,
                    "inhalt": v.inhalt,
                    "bis": v.bis,
                    "ersetzt_von": v.ersetzt_von and name_von(v.ersetzt_von),
                }
                for v in e.verlauf.select_related("ersetzt_von__membre")
            ]
        )

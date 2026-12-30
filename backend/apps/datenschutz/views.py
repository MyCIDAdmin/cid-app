"""Datenschutz — API unter /api/v1/datenschutz/.

  GET/POST/DELETE mein/              eigener Löschantrag : ansehen, stellen, zurückziehen
  POST   mein/daten/                 eigene Daten als ZIP, verlangt das Passwort
  POST   auskunft/                   Daten einer anderen Person als ZIP (App-Admin)
  GET    vorgaenge/                  Anträge und erledigte Vorgänge (Finanzdirektor, App-Admin)
  GET    vorschlaege/                ehemalige Mitglieder nach Ablauf der Frist (App-Admin)
  GET    personen/?q=                Personensuche (App-Admin)
  GET    vorschau/?membre=|user=     was zu klären und zu wissen ist (App-Admin)
  POST   anonymisieren/              unumkehrbar, verlangt `bestaetigung` (App-Admin)
  POST   vorgaenge/<id>/ablehnen/    mit Begründung (App-Admin)
  POST   vorgaenge/<id>/archiv/      Name zu Zahlungen, mit Grund und Protokoll
"""

import json

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.accounts.models import Role, User
from apps.accounts.netz import client_ip
from apps.accounts.permissions import AufsichtLesen, IsDirecteurFinancierOrAbove, IsSuperAdmin
from apps.accounts.services import log_audit_event
from apps.membres.models import Membre
from apps.notifications.email_cid import mail_de_fr
from apps.notifications.models import TypeNotification
from apps.notifications.services import notifier
from apps.rbac.services import has_admin_page_access

from . import anonymisierung as an
from . import auskunft
from .models import Loeschvorgang

BESTAETIGUNG = "ANONYMISIEREN"


def _person(membre, user) -> dict | None:
    if membre is None and user is None:
        return None
    return {
        "membre": str(membre.pk) if membre else None,
        "user": str(user.pk) if user else None,
        "name": an._name(membre, user) or (user.email if user else ""),
        "email": (user.email if user else "") or (membre.email if membre else ""),
        "nummer": membre.numero_membre if membre else "",
        "statut": membre.statut if membre else "",
        "anonym": an.ist_anonym(membre, user),
    }


def _vorgang(v: Loeschvorgang) -> dict:
    return {
        "id": str(v.pk),
        "status": v.status,
        "person": _person(v.membre, v.user),
        "selbst_beantragt": v.selbst_beantragt,
        "grund": v.grund,
        "beantragt_am": v.beantragt_am,
        "frist": v.frist,
        "entschieden_am": v.entschieden_am,
        "ablehnungsgrund": v.ablehnungsgrund,
        "restfunde": v.ergebnis.get("restfunde", {}),
        "archiv_vorhanden": bool(v.archiv),
        "aufbewahren_bis": v.aufbewahren_bis,
    }


class GrundSerializer(serializers.Serializer):
    grund = serializers.CharField(max_length=300, allow_blank=True, required=False, default="")


class PflichtGrundSerializer(serializers.Serializer):
    grund = serializers.CharField(max_length=300)


class MeinAntragView(APIView):
    permission_classes = [IsAuthenticated]

    def _offen(self, request):
        return Loeschvorgang.objects.filter(
            user=request.user, status=Loeschvorgang.Status.BEANTRAGT
        ).first()

    def get(self, request):
        v = self._offen(request)
        return Response(
            {"offen": v is not None, "beantragt_am": v and v.beantragt_am, "frist": v and v.frist}
        )

    def post(self, request):
        eingabe = GrundSerializer(data=request.data)
        eingabe.is_valid(raise_exception=True)
        try:
            with transaction.atomic():
                v = Loeschvorgang.objects.create(
                    user=request.user,
                    membre=getattr(request.user, "membre", None),
                    selbst_beantragt=True,
                    grund=eingabe.validated_data["grund"],
                )
        except IntegrityError:  # schon beantragt : nichts doppelt anlegen
            return self.get(request)
        log_audit_event("loeschung_beantragt", user=request.user, ip_address=client_ip(request))
        name = an._name(v.membre, v.user) or request.user.email
        for admin in User.objects.filter(role=Role.SUPER_ADMIN, is_active=True):
            fr = admin.langue_preferee == "fr"
            notifier(
                admin,
                TypeNotification.DATENSCHUTZ,
                titre="Demande de suppression de données" if fr else "Löschantrag eingegangen",
                message=(
                    f"{name}, à traiter avant le {v.frist:%d/%m/%Y}."
                    if fr
                    else f"{name}, zu bearbeiten bis {v.frist:%d.%m.%Y}."
                ),
                lien="/admin/datenschutz",
            )
        return self.get(request)

    def delete(self, request):
        v = self._offen(request)
        if v is not None:
            v.status = Loeschvorgang.Status.ZURUECKGEZOGEN
            v.entschieden_am = timezone.now()
            v.save(update_fields=["status", "entschieden_am"])
            log_audit_event("loeschung_zurueckgezogen", user=request.user)
        return self.get(request)


def _zip(membre, user) -> HttpResponse:
    antwort = HttpResponse(auskunft.als_zip(membre, user), content_type="application/zip")
    antwort["Content-Disposition"] = 'attachment; filename="MyCID-Daten.zip"'
    antwort["Cache-Control"] = "no-store"
    return antwort


class MeineDatenView(APIView):
    """Eigene Daten herunterladen (Art. 15 und 20 DSGVO). Verlangt das Passwort : eine offen
    gelassene Sitzung reicht nicht."""

    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "otp"

    def post(self, request):
        if not request.user.check_password(str(request.data.get("passwort") or "")):
            return Response({"code": "passwort_falsch"}, status=400)
        log_audit_event("eigene_daten_exportiert", user=request.user, ip_address=client_ip(request))
        return _zip(getattr(request.user, "membre", None), request.user)


class AuskunftView(APIView):
    """Auskunft für eine andere Person, die sie per E-Mail oder Brief verlangt."""

    permission_classes = [IsSuperAdmin]

    def post(self, request):
        membre, user = _ziel(request.data)
        log_audit_event(
            "auskunft_erstellt",
            user=request.user,
            ip_address=client_ip(request),
            objekt_id=str((membre or user).pk),
        )
        return _zip(membre, user)


class VorgaengeView(APIView):
    permission_classes = [IsDirecteurFinancierOrAbove | AufsichtLesen]

    def get(self, request):
        qs = Loeschvorgang.objects.select_related("membre", "user__fan_profil")
        # Finanzen : nur, was ein Archiv hat ; die Datenschutz-Aufsicht sieht alles.
        if not has_admin_page_access(request.user, "page_datenschutz_aufsicht"):
            qs = qs.exclude(aufbewahren_bis__isnull=True)
        return Response([_vorgang(v) for v in qs[:300]])


class VorschlaegeView(APIView):
    permission_classes = [IsSuperAdmin]

    def get(self, request):
        return Response([_person(m, m.user) for m in an.vorschlaege()])


class PersonenView(APIView):
    permission_classes = [IsSuperAdmin]

    def get(self, request):
        worte = request.query_params.get("q", "").split()
        if len("".join(worte)) < 2:
            return Response([])
        membres = Membre.objects.exclude(email__endswith="@" + an.MAIL_DOMAIN)
        konten = User.objects.filter(membre__isnull=True).exclude(
            email__endswith="@" + an.MAIL_DOMAIN
        )
        for w in worte:
            membres = membres.filter(
                Q(prenom__icontains=w)
                | Q(nom__icontains=w)
                | Q(email__icontains=w)
                | Q(numero_membre__icontains=w)
            )
            konten = konten.filter(
                Q(email__icontains=w)
                | Q(fan_profil__prenom__icontains=w)
                | Q(fan_profil__nom__icontains=w)
            )
        return Response(
            [_person(m, m.user) for m in membres.select_related("user")[:20]]
            + [_person(None, u) for u in konten.select_related("fan_profil")[:10]]
        )


def _ziel(daten) -> tuple[Membre | None, User | None]:
    class Eingabe(serializers.Serializer):
        membre = serializers.UUIDField(required=False, allow_null=True)
        user = serializers.UUIDField(required=False, allow_null=True)

    e = Eingabe(data=daten)
    e.is_valid(raise_exception=True)
    if e.validated_data.get("membre"):
        membre = get_object_or_404(Membre, pk=e.validated_data["membre"])
        return membre, membre.user
    if e.validated_data.get("user"):
        user = get_object_or_404(User, pk=e.validated_data["user"])
        return getattr(user, "membre", None), user
    raise serializers.ValidationError("membre oder user fehlt")


class VorschauView(APIView):
    permission_classes = [IsSuperAdmin]

    def get(self, request):
        membre, user = _ziel(request.query_params)
        archiv, bis = an._archiv(membre)
        return Response(
            {
                "person": _person(membre, user),
                "hindernisse": an.hindernisse(membre, user, durch=request.user),
                "hinweise": an.hinweise(membre, user),
                "aufbewahren_bis": bis,
            }
        )


class AnonymisierenView(APIView):
    permission_classes = [IsSuperAdmin]

    def post(self, request):
        membre, user = _ziel(request.data)
        if request.data.get("bestaetigung") != BESTAETIGUNG:
            raise serializers.ValidationError({"bestaetigung": "Bestätigung fehlt."})
        grund = GrundSerializer(data=request.data)
        grund.is_valid(raise_exception=True)
        try:
            v = an.anonymisiere(
                membre, user, durch=request.user, grund=grund.validated_data["grund"]
            )
        except an.NichtMoeglich as exc:
            return Response({"code": "hindernisse", "hindernisse": exc.gruende}, status=409)
        log_audit_event(
            "person_anonymisiert",
            user=request.user,
            ip_address=client_ip(request),
            objekt_id=str(v.pk),
        )
        return Response(_vorgang(v))


class AblehnenView(APIView):
    permission_classes = [IsSuperAdmin]

    def post(self, request, pk):
        eingabe = PflichtGrundSerializer(data=request.data)
        eingabe.is_valid(raise_exception=True)
        v = get_object_or_404(Loeschvorgang, pk=pk, status=Loeschvorgang.Status.BEANTRAGT)
        v.status = Loeschvorgang.Status.ABGELEHNT
        v.ablehnungsgrund = eingabe.validated_data["grund"]
        v.entschieden_am, v.entschieden_von = timezone.now(), request.user
        v.save()
        log_audit_event("loeschung_abgelehnt", user=request.user, objekt_id=str(v.pk))
        if v.user is not None:
            grund = v.ablehnungsgrund
            mail_de_fr(
                v.user.email,
                (
                    "Dein Löschantrag",
                    [
                        "wir können deine Daten im Moment nicht löschen.",
                        f"Grund: {grund}",
                        "Du kannst dich bei Fragen an uns wenden oder dich bei der Berliner "
                        "Beauftragten für Datenschutz und Informationsfreiheit beschweren.",
                    ],
                ),
                (
                    "Votre demande de suppression",
                    [
                        "nous ne pouvons pas supprimer vos données pour le moment.",
                        f"Motif : {grund}",
                        "Vous pouvez nous contacter ou introduire une réclamation auprès de "
                        "l'autorité de protection des données de Berlin.",
                    ],
                ),
            )
        return Response(_vorgang(v))


class ArchivView(APIView):
    """Name und Anschrift zu Zahlungen, z. B. für eine Steuerprüfung. Jeder Zugriff steht mit
    Grund im Protokoll."""

    permission_classes = [IsDirecteurFinancierOrAbove]

    def post(self, request, pk):
        eingabe = PflichtGrundSerializer(data=request.data)
        eingabe.is_valid(raise_exception=True)
        v = get_object_or_404(Loeschvorgang, pk=pk)
        if not v.archiv:
            return Response({"code": "kein_archiv"}, status=404)
        log_audit_event(
            "datenschutz_archiv_geoeffnet",
            user=request.user,
            ip_address=client_ip(request),
            objekt_id=str(v.pk),
            grund=eingabe.validated_data["grund"],
        )
        return Response(json.loads(v.archiv))

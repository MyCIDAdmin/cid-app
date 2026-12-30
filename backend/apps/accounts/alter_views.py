"""API zur Altersgrenze, siehe alter.py.

  GET  auth/alter/                     eigener Stand (auch ohne Freigabe erreichbar)
  POST auth/alter/                     fehlendes Geburtsdatum einmalig angeben
  GET  auth/alter/gesperrt/            Konten ohne Zugang wegen Alter (App-Administrator)
  POST auth/alter/gesperrt/<user>/     falsches Geburtsdatum mit Begründung berichtigen"""

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.rbac.services import has_admin_page_access

from . import alter
from .models import Role, User
from .services import log_audit_event


def _stand(user) -> dict:
    geboren = alter.geburtsdatum(user)
    stand = alter.status(user)
    return {
        "status": stand,
        "frei_ab": alter.frei_ab(geboren) if stand == alter.UNTER_18 else None,
    }


class AngabeSerializer(serializers.Serializer):
    geburtsdatum = serializers.DateField(validators=[alter.plausibel])
    richtig = serializers.BooleanField(validators=[alter.bestaetigt])


class AlterView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(_stand(request.user))

    def post(self, request):
        if alter.geburtsdatum(request.user) is not None:
            # Einmal angegeben ändert es nur noch der Verein, sonst wäre die Grenze wirkungslos.
            raise ValidationError({"geburtsdatum": "Dein Geburtsdatum ist schon gespeichert."})
        daten = AngabeSerializer(data=request.data)
        daten.is_valid(raise_exception=True)
        user = request.user
        user.geburtsdatum = daten.validated_data["geburtsdatum"]
        user.volljaehrig_bestaetigt_am = (
            timezone.now() if alter.jahre(user.geburtsdatum) >= alter.MINDESTALTER else None
        )
        user.save(update_fields=["geburtsdatum", "volljaehrig_bestaetigt_am"])
        log_audit_event("geburtsdatum_angegeben", user=user)
        return Response(_stand(user))


class BerichtigungSerializer(serializers.Serializer):
    geburtsdatum = serializers.DateField(validators=[alter.plausibel])
    begruendung = serializers.CharField(min_length=5, max_length=300)


def _nur_app_admin(user) -> None:
    if user.role != Role.SUPER_ADMIN and not user.is_superuser:
        raise PermissionDenied("Das darf nur der App-Administrator.")


class GesperrteView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not has_admin_page_access(request.user, "page_datenschutz_aufsicht"):
            _nur_app_admin(request.user)
        liste = []
        for u in alter.gesperrte_konten():
            person = getattr(u, "membre", None) or getattr(u, "fan_profil", None)
            geboren = alter.geburtsdatum(u)
            liste.append(
                {
                    "id": str(u.pk),
                    "name": f"{person.prenom} {person.nom}" if person else u.email,
                    "email": u.email,
                    "geburtsdatum": geboren,
                    "frei_ab": alter.frei_ab(geboren),
                    "mitglied": getattr(u, "membre", None) is not None,
                }
            )
        return Response(liste)

    def post(self, request, pk):
        _nur_app_admin(request.user)
        daten = BerichtigungSerializer(data=request.data)
        daten.is_valid(raise_exception=True)
        d = daten.validated_data
        with transaction.atomic():
            user = get_object_or_404(User.objects.select_for_update(), pk=pk)
            membre = getattr(user, "membre", None)
            if membre is not None:
                membre.date_naissance = d["geburtsdatum"]
                membre.save(update_fields=["date_naissance"])
            else:
                user.geburtsdatum = d["geburtsdatum"]
                user.save(update_fields=["geburtsdatum"])
        log_audit_event(
            "geburtsdatum_berichtigt",
            user=request.user,
            ziel=str(user.pk),
            begruendung=d["begruendung"],
        )
        return Response(_stand(user))

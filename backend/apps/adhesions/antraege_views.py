"""Upgrade und weitere Personen : Endpunkte für Mitglied und Büro (Regeln in antraege.py)."""

from django.shortcuts import get_object_or_404
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.rbac.models import NiveauAcces
from apps.rbac.permissions import module_access_permission
from apps.rbac.services import has_admin_page_access

from . import antraege
from .familie_views import _eigene_souscription, _name
from .models import AntragStatus, MitgliedschaftsAntrag, Souscription

_SEITE = "page_justificatifs"
_MODUL = [IsAuthenticated, module_access_permission("adhesions")]


def _json(a: MitgliedschaftsAntrag) -> dict:
    return {
        "id": str(a.id),
        "art": a.art,
        "status": a.status,
        "offre": str(a.offre_id),
        "angebot": a.offre.nom,
        "von_angebot": a.von_offre.nom if a.von_offre else "",
        "betrag": str(a.betrag),
        "cotisation": str(a.cotisation_id) if a.cotisation_id else None,
        "vorname": a.vorname,
        "nachname": a.nachname,
        "geburtsjahr": a.geburtsjahr,
        "beziehung": a.beziehung,
        "ablehnungsgrund": a.ablehnungsgrund,
        "created_at": a.created_at,
    }


class MeineAntraegeView(APIView):
    permission_classes = _MODUL

    def _antwort(self, s: Souscription, status=200):
        s = Souscription.objects.select_related("offre", "campagne", "membre", "rabais").get(
            pk=s.pk
        )
        angebote = antraege._angebote(s)
        offen = s.antraege.exclude(
            status__in=(AntragStatus.ERLEDIGT, AntragStatus.STORNIERT)
        ).select_related("offre", "von_offre")
        return Response(
            {
                "antraege": [_json(a) for a in offen],
                "upgrades": [
                    {
                        "offre": str(ziel.pk),
                        "aufpreis": str(aufpreis),
                        "rabatt": rabais.type_rabais if rabais else "",
                        "buero_zustimmung": ziel.buero_zustimmung,
                    }
                    for ziel, aufpreis, rabais in antraege.moegliche_upgrades(s, angebote)
                ],
                "personen_angebote": [
                    str(o.pk) for o in antraege.angebote_fuer_personen(s, angebote)
                ],
            },
            status=status,
        )

    def get(self, request, pk):
        return self._antwort(_eigene_souscription(request, pk))

    def post(self, request, pk):
        s = _eigene_souscription(request, pk)
        if request.data.get("art") == "upgrade":
            antraege.upgrade_beantragen(s, request.data.get("offre"))
        else:
            antraege.personen_beantragen(s, request.data.get("personen"), request.user)
        return self._antwort(s, status=201)


class AntragView(APIView):
    """Das Mitglied zieht einen offenen Antrag zurück (fremde Anträge : 404)."""

    permission_classes = _MODUL

    def delete(self, request, pk):
        antrag = get_object_or_404(
            MitgliedschaftsAntrag, pk=pk, souscription__membre__user=request.user
        )
        antraege.zurueckziehen(antrag)
        return Response(status=204)


class AntraegeBueroView(APIView):
    permission_classes = _MODUL

    def get(self, request):
        if not has_admin_page_access(request.user, _SEITE):
            raise PermissionDenied()
        offen = (
            MitgliedschaftsAntrag.objects.filter(status=AntragStatus.BEANTRAGT)
            .select_related("offre", "von_offre", "souscription__membre", "souscription__offre")
            .order_by("created_at")[:200]
        )
        return Response(
            [
                {
                    **_json(a),
                    "mitglied": _name(a.souscription.membre),
                    "numero_membre": a.souscription.membre.numero_membre,
                    "voraussetzung": a.offre.description,
                }
                for a in offen
            ]
        )


class AntragEntscheidenView(APIView):
    permission_classes = _MODUL

    def post(self, request, pk):
        if not has_admin_page_access(request.user, _SEITE, required=NiveauAcces.LECTURE_ECRITURE):
            raise PermissionDenied()
        antrag = get_object_or_404(MitgliedschaftsAntrag, pk=pk)
        antraege.entscheiden(
            antrag,
            zustimmen=request.data.get("zustimmen") is True,
            grund=str(request.data.get("grund") or ""),
            von=getattr(request.user, "membre", None),
        )
        return Response(status=204)

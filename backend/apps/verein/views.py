"""Organigramm.

GET   /verein/organigramm/                     sichtbarer Stand (auch ohne Anmeldung ; dann nur, was
                                               die Personen öffentlich freigegeben haben)
      ?ansicht=oeffentlich                     Angemeldete : so sieht es die Öffentlichkeit
      ?entwurf=1                               Vorschau des Entwurfs (Seite „Organigramm“)
GET   /verein/organigramm/export/?typ=pdf|png  Datei, gleiche Parameter, dazu ?sprache=de|fr
POST  /verein/organigramm/{id}/bewerben/       Initiativbewerbung (aktives Mitglied)
GET/PATCH/POST/DELETE /verein/mein-eintrag/    eigene Zustimmung und eigenes Bild
/verein/knoten/, /verein/personen/             Verwaltung (Seite „Organigramm bearbeiten“)
POST  /verein/knoten/freigabe/                 bittet die Berechtigten um das Veröffentlichen
/verein/staende/                               ansehen wie der Entwurf ; veröffentlichen und
                                               zurückholen nur „Organigramm veröffentlichen“
GET/PUT /verein/ueber-uns/                     Texte ; ändern nur „Texte Über uns bearbeiten“
"""

from django.core.cache import cache
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework import mixins, status
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import SAFE_METHODS, AllowAny, BasePermission, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.viewsets import GenericViewSet, ModelViewSet

from apps.accounts.services import log_audit_event
from apps.membres.models import Membre
from apps.rbac.models import NiveauAcces
from apps.rbac.permissions import page_admin_permission
from apps.rbac.services import has_admin_page_access

from . import services
from .models import OrgaKnoten, OrgaPerson, OrgaStand, UeberUnsText
from .notifications import bitte_um_freigabe
from .serializers import KnotenSerializer, PersonSerializer, StandSerializer
from .tasks import uebersetze_knoten_task

VerwaltungsRecht = page_admin_permission(services.SEITE)
TexteRecht = page_admin_permission(services.SEITE_UEBER_UNS, public_read=True)
TEXT_MAX = 3000


class StandRecht(BasePermission):
    """Frühere Stände sieht, wer den Entwurf sieht ; veröffentlichen ist ein eigenes Recht."""

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if request.method in SAFE_METHODS:
            return has_admin_page_access(request.user, services.SEITE)
        return has_admin_page_access(
            request.user, services.SEITE_VEROEFFENTLICHEN, NiveauAcces.LECTURE_ECRITURE
        )


def _lade_ansicht(request) -> tuple[OrgaStand | None, list[dict], bool]:
    angemeldet = request.user.is_authenticated
    oeffentlich = not angemeldet or request.query_params.get("ansicht") == "oeffentlich"
    stand = services.aktueller_stand()
    if request.query_params.get("entwurf") == "1":
        if not angemeldet or not has_admin_page_access(request.user, services.SEITE):
            raise PermissionDenied("Den Entwurf sieht nur, wer das Organigramm pflegt.")
        daten = services.momentaufnahme()
    else:
        daten = stand.daten if stand else []
    user = request.user if angemeldet else None
    return stand, services.ansicht(daten, oeffentlich=oeffentlich, user=user), oeffentlich


class OrganigrammView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        stand, knoten, oeffentlich = _lade_ansicht(request)
        return Response(
            {
                "stand": stand.veroeffentlicht_am if stand else None,
                "oeffentlich": oeffentlich,
                "kann_bewerben": services.aktives_mitglied(request.user) is not None,
                "knoten": knoten,
            }
        )


class ExportView(APIView):
    # Das Erzeugen kostet Rechenzeit : nur angemeldet.
    permission_classes = [IsAuthenticated]

    def get(self, request):
        from .export import als_pdf, als_png

        stand, knoten, oeffentlich = _lade_ansicht(request)
        if not knoten:
            raise NotFound("Es gibt noch kein Organigramm.")
        sprache = "fr" if request.query_params.get("sprache") == "fr" else "de"
        entwurf = request.query_params.get("entwurf") == "1"
        datum = timezone.now() if entwurf or stand is None else stand.veroeffentlicht_am
        pdf = als_pdf(knoten, sprache=sprache, stand=timezone.localtime(datum), entwurf=entwurf)
        png = request.query_params.get("typ") == "png"
        antwort = HttpResponse(
            als_png(pdf) if png else pdf, content_type="image/png" if png else "application/pdf"
        )
        antwort["Content-Disposition"] = (
            f'attachment; filename="CID-Organigramm.{"png" if png else "pdf"}"'
        )
        antwort["Cache-Control"] = "no-store"
        return antwort


class BewerbenView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        services.bewirb_initiativ(
            pk,
            request.user,
            nachricht=str(request.data.get("nachricht", "")),
            verfuegbarkeit=str(request.data.get("verfuegbarkeit", "")),
        )
        return Response({"detail": "ok"}, status=status.HTTP_201_CREATED)


class MeinEintragView(APIView):
    """Nur die Person selbst entscheidet über Name und Bild."""

    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def _person(self, request) -> OrgaPerson | None:
        membre = getattr(request.user, "membre", None)
        if membre is None:
            return None
        person = OrgaPerson.objects.filter(membre=membre).select_related("membre").first()
        # Erst nach der ersten Veröffentlichung bzw. Anfrage : ein Entwurf ist noch keine Zusage.
        if person is None or (person.angefragt_am is None and person.entschieden_am is None):
            return None
        return person

    def _antwort(self, person) -> Response:
        if person is None:
            return Response({"eintrag": None})
        stand, pk = services.aktueller_stand(), str(person.pk)
        aemter = [
            {"titel_de": k["titel_de"], "titel_fr": k["titel_fr"], "vertretung": k["person"] != pk}
            for k in (stand.daten if stand else [])
            if pk in (k["person"], k["vertretung"])
        ]
        return Response(
            {
                "eintrag": {
                    **PersonSerializer(person).data,
                    "aemter": aemter,
                }
            }
        )

    def _muss(self, request) -> OrgaPerson:
        person = self._person(request)
        if person is None:
            raise NotFound("Du stehst nicht im Organigramm.")
        return person

    def get(self, request):
        return self._antwort(self._person(request))

    def patch(self, request):
        person = self._muss(request)
        s = OrgaPerson.Sichtbarkeit
        sichtbarkeit = request.data.get("sichtbarkeit")
        if sichtbarkeit not in (s.OEFFENTLICH, s.INTERN, s.KEINE):
            raise ValidationError({"sichtbarkeit": "Bitte eine Möglichkeit auswählen."})
        person.sichtbarkeit = sichtbarkeit
        person.mit_bild = (
            request.data.get("mit_bild") is True and bool(person.foto) and sichtbarkeit != s.KEINE
        )
        person.entschieden_am = timezone.now()
        person.save()
        log_audit_event(
            "organigramm_zustimmung",
            user=request.user,
            sichtbarkeit=sichtbarkeit,
            mit_bild=person.mit_bild,
        )
        return self._antwort(person)

    def post(self, request):
        person = self._muss(request)
        if "foto" not in request.FILES:
            raise ValidationError({"foto": "Bitte ein Bild auswählen."})
        with transaction.atomic():
            services.setze_foto(person, request.FILES["foto"], selbst=True)
        return self._antwort(person)

    def delete(self, request):
        person = self._muss(request)
        with transaction.atomic():
            services.loesche_foto(person)
        return self._antwort(person)


class KnotenViewSet(ModelViewSet):
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    permission_classes = [VerwaltungsRecht]
    serializer_class = KnotenSerializer
    pagination_class = None
    queryset = OrgaKnoten.objects.select_related(
        "person__membre", "vertretung__membre", "stelle"
    ).prefetch_related("stelle__bewerbungen__membre")

    def list(self, request, *args, **kwargs):
        stand = services.aktueller_stand()
        return Response(
            {
                "knoten": self.get_serializer(self.get_queryset(), many=True).data,
                "geaendert": services.ist_geaendert(),
                "stand": StandSerializer(stand).data if stand else None,
            }
        )

    @staticmethod
    def _uebersetzen(knoten):
        if not knoten.titel_fr or (knoten.aufgaben_de and not knoten.aufgaben_fr):
            transaction.on_commit(lambda: uebersetze_knoten_task.delay(str(knoten.pk)), robust=True)

    def perform_create(self, serializer):
        parent = serializer.validated_data.get("parent")
        self._uebersetzen(serializer.save(reihenfolge=services.ans_ende(parent)))

    def perform_update(self, serializer):
        alt = serializer.instance.parent_id
        parent = serializer.validated_data.get("parent", serializer.instance.parent)
        extra = {}
        if (parent.pk if parent else None) != alt:
            extra["reihenfolge"] = services.ans_ende(parent)
        self._uebersetzen(serializer.save(**extra))

    def perform_destroy(self, instance):
        if instance.kinder.exists():
            raise ValidationError(
                {"detail": "Darunter hängen noch andere Kästchen. Bitte zuerst verschieben."}
            )
        instance.delete()

    @action(detail=False, methods=["post"])
    def freigabe(self, request):
        if not services.ist_geaendert():
            raise ValidationError({"detail": "Es gibt keine offenen Änderungen."})
        if not cache.add(f"organigramm-freigabe:{request.user.pk}", 1, 600):
            raise ValidationError({"detail": "Du hast gerade schon um Freigabe gebeten."})
        return Response({"empfaenger": bitte_um_freigabe(request.user)})

    @action(detail=True, methods=["post"])
    def verschieben(self, request, pk=None):
        schritt = {"hoch": -1, "runter": 1}.get(request.data.get("richtung"))
        if schritt is None:
            raise ValidationError({"richtung": "hoch oder runter"})
        services.verschiebe(self.get_object(), schritt)
        return Response({"detail": "ok"})

    @action(detail=True, methods=["post"])
    def ausschreiben(self, request, pk=None):
        frist = request.data.get("frist") or None
        if frist is not None:
            try:
                frist = parse_date(str(frist))
            except ValueError:
                frist = None
            if frist is None:
                raise ValidationError({"frist": "Ungültiges Datum."})
        knoten = self.get_object()
        services.schreibe_aus(
            knoten, request.user, oeffentlich=request.data.get("oeffentlich") is True, frist=frist
        )
        return Response(self.get_serializer(self.get_queryset().get(pk=knoten.pk)).data)


class PersonViewSet(GenericViewSet):
    permission_classes = [VerwaltungsRecht]
    serializer_class = PersonSerializer
    parser_classes = [JSONParser, MultiPartParser, FormParser]
    queryset = OrgaPerson.objects.select_related("membre")

    def create(self, request):
        """{"membre": id} findet oder legt an ; {"name": "…"} legt eine Person ohne Konto an."""
        if request.data.get("membre"):
            membre = get_object_or_404(Membre, pk=request.data["membre"])
            person, _neu = OrgaPerson.objects.get_or_create(membre=membre)
        else:
            name = str(request.data.get("name", ""))[:120].strip()
            if not name:
                raise ValidationError(
                    {"name": "Bitte ein Mitglied auswählen oder einen Namen eingeben."}
                )
            person = OrgaPerson.objects.create(name=name)
        return Response(self.get_serializer(person).data, status=status.HTTP_201_CREATED)

    def partial_update(self, request, pk=None):
        """Zustimmung bestätigen — nur für Personen ohne Konto ; Mitglieder entscheiden selbst."""
        person = self.get_object()
        if person.membre_id:
            raise PermissionDenied("Mitglieder entscheiden selbst in der App.")
        ja = request.data.get("zustimmung") is True
        s = OrgaPerson.Sichtbarkeit
        person.sichtbarkeit = s.OEFFENTLICH if ja else s.OFFEN
        person.mit_bild = ja
        person.entschieden_am = timezone.now() if ja else None
        person.bestaetigt_von = request.user if ja else None
        person.save()
        log_audit_event("organigramm_zustimmung", user=request.user, person=person.name, ja=ja)
        return Response(self.get_serializer(person).data)

    @action(detail=True, methods=["post", "delete"])
    def foto(self, request, pk=None):
        person = self.get_object()
        with transaction.atomic():
            if request.method == "DELETE":
                services.loesche_foto(person)
            else:
                if "foto" not in request.FILES:
                    raise ValidationError({"foto": "Bitte ein Bild auswählen."})
                services.setze_foto(person, request.FILES["foto"], selbst=False)
        return Response(self.get_serializer(person).data)


class StandViewSet(mixins.ListModelMixin, GenericViewSet):
    permission_classes = [StandRecht]
    serializer_class = StandSerializer
    pagination_class = None
    queryset = OrgaStand.objects.select_related("veroeffentlicht_von__membre")

    def create(self, request):
        """Entwurf veröffentlichen."""
        stand = services.veroeffentliche(request.user, str(request.data.get("notiz", "")))
        services.raeume_personen_auf()
        log_audit_event("organigramm_veroeffentlicht", user=request.user, stand=stand.nummer)
        return Response(self.get_serializer(stand).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def wiederherstellen(self, request, pk=None):
        services.stelle_wieder_her(self.get_object())
        return Response({"detail": "ok"})


class UeberUnsView(APIView):
    """Nur geänderte Texte ; für alle anderen zeigt die App ihre mitgelieferten Texte."""

    permission_classes = [TexteRecht]

    @staticmethod
    def _texte() -> dict:
        return {t.schluessel: {"de": t.de, "fr": t.fr} for t in UeberUnsText.objects.all()}

    def get(self, request):
        return Response({"texte": self._texte()})

    def put(self, request):
        """{"texte": {schluessel: {"de", "fr"} | null}} ; null = Text der App."""
        texte = request.data.get("texte")
        if not isinstance(texte, dict) or not texte:
            raise ValidationError({"texte": "Es wurde nichts übergeben."})
        with transaction.atomic():
            for schluessel, wert in texte.items():
                if schluessel not in UeberUnsText.SCHLUESSEL:
                    raise ValidationError({"texte": f"Unbekannter Text: {str(schluessel)[:60]}"})
                if wert is None:
                    UeberUnsText.objects.filter(pk=schluessel).delete()
                    continue
                if not isinstance(wert, dict):
                    raise ValidationError({"texte": "Ungültiges Format."})
                de, fr = (str(wert.get(s) or "").strip() for s in ("de", "fr"))
                if not de or not fr:
                    raise ValidationError(
                        {"texte": "Bitte jeden Text auf Deutsch und Französisch ausfüllen."}
                    )
                if max(len(de), len(fr)) > TEXT_MAX:
                    raise ValidationError(
                        {"texte": f"Ein Text ist zu lang (höchstens {TEXT_MAX} Zeichen)."}
                    )
                UeberUnsText.objects.update_or_create(
                    pk=schluessel, defaults={"de": de, "fr": fr, "geaendert_von": request.user}
                )
        log_audit_event("ueber_uns_geaendert", user=request.user, texte=sorted(texte))
        return Response({"texte": self._texte()})

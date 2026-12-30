"""
Vues API — app membres (TDD §2.4, complété AHM-51) :
  GET            /membres/                      — liste (scope selon rôle)
  POST           /membres/                      — créer (RH+)
  GET            /membres/{id}/                 — détail (scope selon rôle)
  PATCH/PUT      /membres/{id}/                 — modifier (RH+ : toute
                                                    fiche ; Membre : sa propre
                                                    fiche, champs personnels
                                                    uniquement — voir
                                                    MembrePermission /
                                                    MembreSerializer)
  DELETE         /membres/{id}/                 — supprimer (Bureau Admin+)
  POST           /membres/supprimer-lot/        — supprimer plusieurs fiches (Bureau Admin+)
  POST           /membres/{id}/changer_statut/  — changer le statut (RH+)
  GET/PATCH      /membres/moi/                  — fiche du compte connecté (bouton "Mon profil",
                                                    ajouté le 2026-09-28), sans connaître son id
"""

from django.db import transaction
from django.db.models import Prefetch
from django.db.models.deletion import ProtectedError
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters as drf_filters
from rest_framework import serializers, status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.pagination import CursorPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.viewsets import ModelViewSet

from apps.accounts.netz import client_ip
from apps.accounts.services import log_audit_event
from apps.rbac.exceptions import Conflict
from apps.rbac.permissions import module_access_permission
from apps.rbac.services import has_admin_page_access

from .filters import MembreFilter
from .models import Membre, StatutMembre
from .permissions import MembrePermission
from .serializers import MembreListSerializer, MembreSerializer

# Obergrenze pro Sammel-Löschung : eine Seite der Liste hat 20 Einträge, „alle Treffer“ bleibt
# bewusst begrenzt, damit ein Fehlklick nicht Hunderte Karten auf einmal trifft.
MAX_SAMMELLOESCHUNG = 200


class SammelLoeschenSerializer(serializers.Serializer):
    ids = serializers.ListField(
        child=serializers.UUIDField(), allow_empty=False, max_length=MAX_SAMMELLOESCHUNG
    )


class MembreCursorPagination(CursorPagination):
    """Pagination cursor-based (TDD §2.3) — l'ordre doit correspondre à
    Membre.Meta.ordering (nom, prenom) ; id (UUID) sert de départage stable
    pour deux membres homonymes."""

    page_size = 20
    ordering = ("nom", "prenom", "id")


class MembreOrderingFilter(drf_filters.OrderingFilter):
    """Tri du Verzeichnis (paramètre `ordering`, liste blanche — un champ inconnu est ignoré).

    Sert aussi à MembreCursorPagination : DRF y utilise le premier backend de filtre qui expose
    `get_ordering`. On complète toujours l'ordre par (nom, prenom, id) pour qu'il soit total —
    indispensable pour que la pagination par curseur reste stable (homonymes, valeurs égales)."""

    ordering_fields = ["nom", "prenom", "numero_membre", "statut", "ville_de", "date_adhesion"]
    ordering_param = "ordering"
    DEPARTAGE = ("nom", "prenom", "id")

    def get_ordering(self, request, queryset, view):
        champs = list(super().get_ordering(request, queryset, view) or [])
        deja = {champ.lstrip("-") for champ in champs}
        champs.extend(champ for champ in self.DEPARTAGE if champ not in deja)
        return champs


class MembreViewSet(ModelViewSet):
    # apps.rbac Phase B (ajouté le 2026-09-23) : module_access_permission("membres") est une
    # porte SUPPLÉMENTAIRE (DRF combine permission_classes en ET logique) — elle ouvre l'accès
    # à un rôle personnalisé selon la matrice Rôle×Module, jamais à la place de MembrePermission
    # qui reste la source de vérité pour les 5 rôles système et pour le scope objet par objet.
    permission_classes = [MembrePermission, module_access_permission("membres")]
    pagination_class = MembreCursorPagination
    filter_backends = [MembreOrderingFilter, DjangoFilterBackend, drf_filters.SearchFilter]
    filterset_class = MembreFilter
    search_fields = ["nom", "prenom", "numero_membre", "email"]

    def get_queryset(self):
        from apps.adhesions.models import Souscription

        queryset = Membre.objects.select_related("user").prefetch_related(
            Prefetch(
                "souscriptions",
                queryset=Souscription.objects.select_related("offre", "campagne").order_by(
                    "-campagne__annee", "-campagne__date_debut"
                ),
                to_attr="souscriptions_recentes",
            )
        )
        user = self.request.user
        if not user or not user.is_authenticated:
            return queryset.none()
        # Protection IDOR (SCD §2.3, A01) : sous le niveau RH, un membre ne
        # voit jamais la liste des autres — uniquement sa propre fiche, si
        # elle existe et est liée à son compte.
        # Rechte-Umbau (Nov. 2026) : "alle sehen" = Lesen auf der Seite page_membres, wie in
        # MembrePermission.
        if not has_admin_page_access(user, "page_membres"):
            return queryset.filter(user=user)
        return queryset

    def get_serializer_class(self):
        if self.action == "list":
            return MembreListSerializer
        return MembreSerializer

    def perform_destroy(self, instance):
        """ProtectedError (ex. Souscription liée, on_delete=PROTECT) -> 409, comme
        apps.rbac.views.RoleViewSet.perform_destroy pour le cas analogue."""
        try:
            instance.delete()
        except ProtectedError as exc:
            raise Conflict(
                "Ce membre a encore des données liées (souscriptions, cotisations, "
                "commandes...) — impossible de le supprimer directement."
            ) from exc

    def get_permissions(self):
        # Das eigene Profil hängt nicht an der Rechtematrix : ohne Profil gibt es keinen Beitritt
        # (Daten bestätigen, Ausweisnummer ergänzen), und jeder darf die eigenen Daten sehen.
        if self.action == "moi":
            return [IsAuthenticated()]
        return super().get_permissions()

    @action(detail=False, methods=["post"], url_path="supprimer-lot")
    def supprimer_lot(self, request):
        """Sammel-Löschen (Bureau Admin+). Jede Karte läuft in einer eigenen Transaktion : eine
        geschützte Karte (Mitgliedschaften, Zahlungen, Bestellungen → ProtectedError) oder die
        eigene Karte des Anfragenden wird übersprungen und mit Grund gemeldet, die übrigen
        werden gelöscht. Antwort : {"geloescht": n, "uebersprungen": [{id, name, grund}]}."""
        eingabe = SammelLoeschenSerializer(data=request.data)
        eingabe.is_valid(raise_exception=True)
        ids = list(dict.fromkeys(eingabe.validated_data["ids"]))

        gefunden = {m.id: m for m in self.get_queryset().filter(id__in=ids)}
        geloescht = 0
        uebersprungen = []
        for membre_id in ids:
            membre = gefunden.get(membre_id)
            if membre is None:
                uebersprungen.append({"id": str(membre_id), "name": "", "grund": "nicht_gefunden"})
                continue
            name = f"{membre.prenom} {membre.nom}".strip()
            if membre.user_id is not None and membre.user_id == request.user.id:
                uebersprungen.append({"id": str(membre_id), "name": name, "grund": "eigene_karte"})
                continue
            try:
                with transaction.atomic():
                    membre.delete()
            except ProtectedError:
                uebersprungen.append({"id": str(membre_id), "name": name, "grund": "geschuetzt"})
                continue
            geloescht += 1
        return Response({"geloescht": geloescht, "uebersprungen": uebersprungen})

    @action(detail=False, methods=["get", "patch"], url_path="moi")
    def moi(self, request):
        """Fiche Membre du compte connecté (bouton "Mein Profil" du menu utilisateur, ajouté le
        2026-09-28) — évite au frontend de devoir d'abord connaître l'id de sa propre fiche pour
        y accéder. `detail=False` place cette action AVANT la route générique `{pk}/` dans
        l'ordre d'inclusion du DefaultRouter (SimpleRouter.routes : list, extra list actions,
        PUIS detail), donc pas de collision malgré le regex de pk non restreint à un UUID (voir
        urls.py). Réutilise `MembreSerializer` tel quel : le verrouillage des champs
        administratifs (__init__) et le masquage CIN/passeport (to_representation) s'appliquent
        déjà automatiquement via `self.get_serializer_context()` (contient `request`) — mais ici
        `membre.user_id == user.id` est toujours vrai par construction, donc le CIN/passeport
        démasqué et les seules restrictions liées au rôle du compte s'appliquent normalement.
        404 (pas 403/{}) si aucune fiche Membre n'est liée à ce compte (superuser, RH créé hors
        auto-inscription — voir authStore.CidUser.statut_membre côté frontend) : signale
        clairement au frontend qu'il n'y a rien à éditer ici plutôt qu'une erreur ambiguë."""
        membre = Membre.objects.select_related("user").filter(user=request.user).first()
        if membre is None:
            return Response(
                {
                    "code": "aucune_fiche_membre",
                    "message": "Aucune fiche membre n'est liée à ce compte.",
                    "details": {},
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        if request.method == "GET":
            serializer = MembreSerializer(membre, context=self.get_serializer_context())
            return Response(serializer.data)
        serializer = MembreSerializer(
            membre, data=request.data, partial=True, context=self.get_serializer_context()
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    @action(detail=True, methods=["post"], url_path="ausweis")
    def ausweis(self, request, pk=None):
        """Ausweis- und Passnummer einer Karte im Klartext, jeder Abruf steht im Protokoll."""
        membre = self.get_object()
        if membre.user_id != request.user.id:
            if not has_admin_page_access(request.user, "page_membres"):
                raise PermissionDenied()
            log_audit_event(
                "ausweis_angesehen",
                user=request.user,
                ip_address=client_ip(request),
                objekt_id=str(membre.pk),
            )
        return Response({"cin": membre.cin or "", "passeport": membre.passeport or ""})

    @action(detail=True, methods=["post"], url_path="changer_statut")
    def changer_statut(self, request, pk=None):
        membre = self.get_object()
        nouveau_statut = request.data.get("statut")
        if nouveau_statut not in StatutMembre.values:
            return Response(
                {
                    "code": "statut_invalide",
                    "message": "Statut invalide.",
                    "details": {"choix_possibles": list(StatutMembre.values)},
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        membre.statut = nouveau_statut
        membre.save(update_fields=["statut", "updated_at"])
        return Response(MembreSerializer(membre, context=self.get_serializer_context()).data)

from django.urls import path
from rest_framework.routers import DefaultRouter

from .antraege_views import AntraegeBueroView, AntragEntscheidenView, AntragView, MeineAntraegeView
from .familie_views import (
    EinladungAblehnenView,
    EinladungAnnehmenView,
    EinladungView,
    ErwachsenerEinladungView,
    ErwachsenerView,
    FamilienberichtView,
    FamilienpaketeView,
    KindDetailView,
    MeineEinladungenView,
    PersonAngebotView,
    VorjahrFamilieView,
)
from .views import (
    CampagneAdhesionViewSet,
    JustificatifRabaisViewSet,
    MeineKarteView,
    OffreAdhesionViewSet,
    RabaisOffreViewSet,
    SouscriptionViewSet,
)

app_name = "adhesions"

router = DefaultRouter()
router.register("campagnes", CampagneAdhesionViewSet, basename="campagne")
router.register("offres", OffreAdhesionViewSet, basename="offre")
router.register("rabais", RabaisOffreViewSet, basename="rabais")
router.register("souscriptions", SouscriptionViewSet, basename="souscription")
router.register("justificatifs", JustificatifRabaisViewSet, basename="justificatif")

urlpatterns = [
    path("souscriptions/<uuid:pk>/antraege/", MeineAntraegeView.as_view(), name="antraege"),
    path("antraege/", AntraegeBueroView.as_view(), name="antraege-buero"),
    path("antraege/<uuid:pk>/", AntragView.as_view(), name="antrag"),
    path(
        "antraege/<uuid:pk>/entscheiden/",
        AntragEntscheidenView.as_view(),
        name="antrag-entscheiden",
    ),
    path(
        "souscriptions/<uuid:pk>/kinder/<uuid:kind_pk>/",
        KindDetailView.as_view(),
        name="familie-kind",
    ),
    path(
        "souscriptions/<uuid:pk>/erwachsene/<uuid:erw_pk>/",
        ErwachsenerView.as_view(),
        name="familie-erwachsener",
    ),
    path(
        "souscriptions/<uuid:pk>/erwachsene/<uuid:erw_pk>/einladung/",
        ErwachsenerEinladungView.as_view(),
        name="familie-einladung-senden",
    ),
    path("familienpakete/", FamilienpaketeView.as_view(), name="familienpakete"),
    path("familienpakete/bericht/", FamilienberichtView.as_view(), name="familien-bericht"),
    path("familienpakete/vorjahr/", VorjahrFamilieView.as_view(), name="familien-vorjahr"),
    path(
        "familienpakete/personen/<str:typ>/<uuid:pk>/",
        PersonAngebotView.as_view(),
        name="familie-person-angebot",
    ),
    path("einladungen/<str:token>/", EinladungView.as_view(), name="einladung"),
    path(
        "einladungen/<str:token>/annehmen/",
        EinladungAnnehmenView.as_view(),
        name="einladung-annehmen",
    ),
    path(
        "einladungen/<str:token>/ablehnen/",
        EinladungAblehnenView.as_view(),
        name="einladung-ablehnen",
    ),
    path("meine-einladungen/", MeineEinladungenView.as_view(), name="meine-einladungen"),
    path("karte/mein/", MeineKarteView.as_view(), name="meine-karte"),
    *router.urls,
]

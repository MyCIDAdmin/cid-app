from django.urls import path
from rest_framework.routers import DefaultRouter

from . import views

app_name = "verein"

router = DefaultRouter()
router.register("knoten", views.KnotenViewSet, basename="knoten")
router.register("personen", views.PersonViewSet, basename="person")
router.register("staende", views.StandViewSet, basename="stand")

urlpatterns = [
    path("organigramm/", views.OrganigrammView.as_view(), name="organigramm"),
    path("organigramm/export/", views.ExportView.as_view(), name="export"),
    path("organigramm/<uuid:pk>/bewerben/", views.BewerbenView.as_view(), name="bewerben"),
    path("mein-eintrag/", views.MeinEintragView.as_view(), name="mein-eintrag"),
    path("ueber-uns/", views.UeberUnsView.as_view(), name="ueber-uns"),
    *router.urls,
]

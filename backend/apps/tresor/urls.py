from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

app_name = "tresor"

router = SimpleRouter()
router.register("zugaenge", views.ZugaengeViewSet, basename="zugang")
router.register("eintraege", views.EintragViewSet, basename="eintrag")

urlpatterns = [
    path("status/", views.StatusView.as_view(), name="status"),
    path("einrichten/", views.EinrichtenView.as_view(), name="einrichten"),
    path("zugang/", views.ZugangView.as_view(), name="mein-zugang"),
    path("rotieren/", views.RotierenView.as_view(), name="rotieren"),
    path("alles/", views.AllesView.as_view(), name="alles"),
    path("wiederherstellen/", views.WiederherstellenView.as_view(), name="wiederherstellen"),
    path("notfall/", views.NotfallView.as_view(), name="notfall"),
    path("uebergabe/", views.UebergabeView.as_view(), name="uebergabe"),
    *router.urls,
]

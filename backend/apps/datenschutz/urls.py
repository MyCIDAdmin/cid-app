from django.urls import path

from . import views

app_name = "datenschutz"

urlpatterns = [
    path("mein/", views.MeinAntragView.as_view(), name="mein"),
    path("mein/daten/", views.MeineDatenView.as_view(), name="mein-daten"),
    path("auskunft/", views.AuskunftView.as_view(), name="auskunft"),
    path("vorgaenge/", views.VorgaengeView.as_view(), name="vorgaenge"),
    path("vorgaenge/<uuid:pk>/ablehnen/", views.AblehnenView.as_view(), name="ablehnen"),
    path("vorgaenge/<uuid:pk>/archiv/", views.ArchivView.as_view(), name="archiv"),
    path("vorschlaege/", views.VorschlaegeView.as_view(), name="vorschlaege"),
    path("personen/", views.PersonenView.as_view(), name="personen"),
    path("vorschau/", views.VorschauView.as_view(), name="vorschau"),
    path("anonymisieren/", views.AnonymisierenView.as_view(), name="anonymisieren"),
]

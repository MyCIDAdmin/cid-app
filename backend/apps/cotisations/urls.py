from django.urls import path, re_path
from rest_framework.routers import DefaultRouter

from .korrektur_views import KorrekturViewSet, TeilzahlungView
from .views import ArticleCatalogueViewSet, ConfigurationRelanceViewSet, CotisationViewSet
from .webhooks import PayPalWebhookView, StripeWebhookView
from .zahlungseingang_views import (
    ImportListenWertViewSet,
    ZahlungseingangViewSet,
    ZahlungsImportBestaetigenView,
    ZahlungsImportPruefenView,
    ZahlungsImportTemplateView,
)
from .zahlungshinweis_views import (
    ErinnerungsRegelViewSet,
    PayPalTestView,
    QrBildView,
    ZahlungsdatenView,
    ZahlungshinweisView,
    ZahlungsverbindungView,
)

app_name = "cotisations"

router = DefaultRouter()
# Enregistrés AVANT le préfixe "" ci-dessous : CotisationViewSet accepte un préfixe vide, dont la
# route de détail (^(?P<pk>[^/.]+)/$) matcherait sinon "configurations-relance"/"articles-
# catalogue" comme un pk.
router.register(
    "configurations-relance", ConfigurationRelanceViewSet, basename="configuration-relance"
)
router.register("import-listen", ImportListenWertViewSet, basename="import-listenwert")
router.register("zahlungseingaenge", ZahlungseingangViewSet, basename="zahlungseingang")
router.register("erinnerungsregeln", ErinnerungsRegelViewSet, basename="erinnerungsregel")
router.register("korrekturen", KorrekturViewSet, basename="korrektur")
router.register("articles-catalogue", ArticleCatalogueViewSet, basename="article-catalogue")
router.register("", CotisationViewSet, basename="cotisation")

urlpatterns = [
    path("zahlungshinweise/", ZahlungshinweisView.as_view(), name="zahlungshinweise"),
    path("teilzahlungen/", TeilzahlungView.as_view(), name="teilzahlungen"),
    path("zahlungsdaten/", ZahlungsdatenView.as_view(), name="zahlungsdaten"),
    path("zahlungsverbindung/", ZahlungsverbindungView.as_view(), name="zahlungsverbindung"),
    re_path(
        r"^zahlungsverbindung/qr/(?P<art>bank|paypal)/$", QrBildView.as_view(), name="zahlungs-qr"
    ),
    path("zahlungsverbindung/paypal-testen/", PayPalTestView.as_view(), name="paypal-testen"),
    path(
        "import-zahlungen/pruefen/",
        ZahlungsImportPruefenView.as_view(),
        name="zahlungen-import-pruefen",
    ),
    path(
        "import-zahlungen/bestaetigen/",
        ZahlungsImportBestaetigenView.as_view(),
        name="zahlungen-import-bestaetigen",
    ),
    path(
        "import-zahlungen/template/",
        ZahlungsImportTemplateView.as_view(),
        name="zahlungen-import-template",
    ),
    # Webhooks PSP (AHM-46) : vues Django brutes, pas DRF — voir docstring de webhooks.py. Placés
    # avant `router.urls` pour la même raison que ci-dessus (éviter que la route de détail du
    # router ne les intercepte comme un pk).
    path("webhooks/stripe/", StripeWebhookView.as_view(), name="webhook-stripe"),
    path("webhooks/paypal/", PayPalWebhookView.as_view(), name="webhook-paypal"),
] + router.urls

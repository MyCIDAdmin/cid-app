"""
Tests — apps.communaute.storage.PublicationsStorage.

Même régression que apps.boutique.tests.test_storage (voir sa docstring) : sans
`MINIO_PUBLIC_ENDPOINT`, l'URL générée pointe vers l'endpoint MinIO INTERNE, jamais
joignable depuis le navigateur — "icône image cassée" pour les photos du fil.
"""

from django.core.cache import cache
from django.test import override_settings

from apps.communaute.storage import AlbumsStorage, FilStorage, PublicationsStorage
from apps.membres.storage import MembrePhotoStorage


def test_url_utilise_lendpoint_interne_sans_endpoint_public_configure(settings):
    settings.MINIO_PUBLIC_ENDPOINT = ""
    storage = PublicationsStorage()
    assert storage.custom_domain is None


@override_settings(
    MINIO_PUBLIC_ENDPOINT="cid-media-production.up.railway.app",
    MINIO_PUBLIC_USE_SSL=True,
)
def test_url_utilise_lendpoint_public_quand_configure():
    storage = PublicationsStorage()
    url = storage.url("fil/abc123/photo.jpg")
    assert url == "https://cid-media-production.up.railway.app/cid-media/fil/abc123/photo.jpg"


@override_settings(MINIO_PUBLIC_ENDPOINT="localhost:9000", MINIO_PUBLIC_USE_SSL=False)
def test_url_publique_sans_ssl_en_http():
    storage = PublicationsStorage()
    url = storage.url("fil/abc123/photo.jpg")
    assert url.startswith("http://localhost:9000/cid-media/")


# --- Alben und Neuigkeiten : seit 30.12.2026 nur über signierte Links ------------------------


@override_settings(
    MINIO_PUBLIC_ENDPOINT="cid-media-production.up.railway.app",
    MINIO_PUBLIC_USE_SSL=True,
)
def test_private_bilder_signiert_ueber_den_oeffentlichen_endpunkt():
    cache.clear()
    for storage in (AlbumsStorage(), FilStorage(), MembrePhotoStorage()):
        url = storage.url("albums/abc123/def456/photo.jpg")
        assert url.startswith(
            "https://cid-media-production.up.railway.app/cid-media/albums/abc123/def456/photo.jpg?"
        )
        assert "Signature=" in url
    cache.clear()

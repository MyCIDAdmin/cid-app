"""Bilder und Dokumente, die nur Berechtigte sehen sollen (30.12.2026).

Sie liegen im selben Bucket wie die öffentlichen Bilder, aber in Ordnern, die ohne Signatur nicht
lesbar sind (setup_minio_buckets gibt nur OEFFENTLICHE_ORDNER frei). Die App signiert die Links.
Ein Link bleibt einige Stunden gleich, damit der Browser das Bild zwischenspeichern kann.
"""

import hashlib

from django.conf import settings
from django.core.cache import cache

from apps.adhesions.storage import SignierterLink

# Ordner in cid-media, die jeder lesen darf. Alles andere braucht einen signierten Link.
OEFFENTLICHE_ORDNER = ("configuration-site/", "fan-club/", "umfragen/", "adhesions/offres/")

# Ordner, die PrivatBildStorage nutzt ; hier räumt datenschutz/fristen.py verwaiste Dateien auf.
PRIVATE_ORDNER = ("membres/", "albums/", "fil/")

GUELTIG = 24 * 3600
GLEICHER_LINK = 12 * 3600


class PrivatBildStorage(SignierterLink):
    bucket_name = settings.AWS_STORAGE_BUCKET_NAME
    querystring_expire = GUELTIG
    default_acl = None
    file_overwrite = False

    def url(self, name, parameters=None, expire=None, http_method=None):
        if parameters or expire or http_method:
            return super().url(name, parameters, expire, http_method)
        schluessel = "bild:" + hashlib.sha256(str(name).encode()).hexdigest()
        link = cache.get(schluessel)
        if link is None:
            link = super().url(name)
            cache.set(schluessel, link, GLEICHER_LINK)
        return link

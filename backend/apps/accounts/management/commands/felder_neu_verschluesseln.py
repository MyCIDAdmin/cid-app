"""Verschlüsselte Felder mit dem ersten Schlüssel aus SECRET_FIELD_KEY neu schreiben.

Ablauf (docs/RAILWAY.md) : 1. neuen Schlüssel VOR den alten setzen, durch Komma getrennt,
2. diesen Befehl ausführen, 3. alten Schlüssel entfernen. Bricht ab, sobald sich ein Wert mit
keinem Schlüssel lesen lässt ; geschrieben wird dann nichts.
"""

from cryptography.fernet import InvalidToken
from django.apps import apps
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from encrypted_model_fields.fields import CRYPTER, EncryptedMixin


class Command(BaseCommand):
    help = "Schreibt alle verschlüsselten Felder mit dem ersten Schlüssel aus SECRET_FIELD_KEY neu."

    def add_arguments(self, parser):
        parser.add_argument("--pruefen", action="store_true", help="Nur prüfen, nichts schreiben.")

    @transaction.atomic
    def handle(self, *args, pruefen=False, **options):
        q = connection.ops.quote_name
        for modell in apps.get_models():
            for feld in modell._meta.local_concrete_fields:
                if not isinstance(feld, EncryptedMixin):
                    continue
                tabelle, spalte, pk = (
                    q(modell._meta.db_table),
                    q(feld.column),
                    q(modell._meta.pk.column),
                )
                with connection.cursor() as c:
                    c.execute(  # nosec B608 — Namen aus dem Datenmodell, keine Eingaben
                        f"SELECT {pk}, {spalte} FROM {tabelle} "
                        f"WHERE {spalte} IS NOT NULL AND {spalte} <> ''"
                    )
                    zeilen = c.fetchall()
                    for schluessel, wert in zeilen:
                        try:
                            neu = CRYPTER.rotate(wert.encode()).decode()
                        except InvalidToken:
                            raise CommandError(
                                f"{modell._meta.label}.{feld.name} : ein Wert passt zu keinem "
                                "Schlüssel. Es wurde nichts geändert."
                            ) from None
                        if not pruefen:
                            c.execute(
                                f"UPDATE {tabelle} SET {spalte} = %s WHERE {pk} = %s",  # nosec B608
                                [neu, schluessel],
                            )
                self.stdout.write(f"{modell._meta.label}.{feld.name}: {len(zeilen)}")
        self.stdout.write("Nur geprüft." if pruefen else "Fertig.")

"""Datenschutz — Löschanträge und Anonymisierung einzelner Personen (Art. 17 DSGVO, 29.12.2026)."""

import uuid
from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone
from encrypted_model_fields.fields import EncryptedTextField

FRIST_TAGE = 30  # Art. 12 Abs. 3 DSGVO : spätestens innerhalb eines Monats


class Loeschvorgang(models.Model):
    """Ein Vorgang je Person : Antrag (selbst oder durch das Büro) → anonymisiert, abgelehnt oder
    zurückgezogen. Nach der Anonymisierung steht hier kein Name mehr ; nur bei Personen mit
    Zahlungen liegt er verschlüsselt in `archiv` bis `aufbewahren_bis`."""

    class Status(models.TextChoices):
        BEANTRAGT = "beantragt", "Beantragt"
        ANONYMISIERT = "anonymisiert", "Anonymisiert"
        ABGELEHNT = "abgelehnt", "Abgelehnt"
        ZURUECKGEZOGEN = "zurueckgezogen", "Zurückgezogen"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    membre = models.ForeignKey(
        "membres.Membre", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.BEANTRAGT)
    selbst_beantragt = models.BooleanField(default=False)
    grund = models.CharField(max_length=300, blank=True)
    beantragt_am = models.DateTimeField(default=timezone.now)
    entschieden_am = models.DateTimeField(null=True, blank=True)
    entschieden_von = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    ablehnungsgrund = models.CharField(max_length=300, blank=True)
    ergebnis = models.JSONField(default=dict, blank=True)  # nur Anzahlen, keine Inhalte
    # Höchste Mitgliedsnummer des Jahrgangs zum Zeitpunkt : verhindert, dass eine frei gewordene
    # Nummer neu vergeben wird (Membre._generate_numero_membre).
    nummernstand = models.CharField(max_length=20, blank=True)
    archiv = EncryptedTextField(blank=True, default="")
    aufbewahren_bis = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["-beantragt_am"]
        constraints = [
            models.UniqueConstraint(
                fields=["user"],
                condition=models.Q(status="beantragt"),
                name="datenschutz_ein_offener_antrag",
            )
        ]

    def __str__(self):
        return f"{self.get_status_display()} ({self.beantragt_am:%d.%m.%Y})"

    @property
    def frist(self):
        return timezone.localdate(self.beantragt_am) + timedelta(days=FRIST_TAGE)

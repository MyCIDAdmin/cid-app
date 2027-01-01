"""Tresor : Zugänge und Passwörter des Vereins, nur für freigeschaltete App-Administratoren.

Verschlüsselt wird im Browser (frontend/src/utils/tresorKrypto.ts). Der Server kennt weder ein
Tresor-Passwort noch den Wiederherstellungscode noch den Tresorschlüssel :

  Tresorschlüssel (AES-256)   verschlüsselt die Einträge
  je Person ein Schlüsselpaar (RSA-OAEP) ; der Tresorschlüssel liegt für sie verpackt vor, ihr
  privater Schlüssel ist mit ihrem eigenen Tresor-Passwort verschlüsselt
  Wiederherstellungscode      verpackt den Tresorschlüssel ein weiteres Mal

Im Klartext bleiben nur Angaben für Liste, Übergabe und Erinnerungen (Titel, Zuständige, Ablauf).
"""

import uuid

from django.conf import settings
from django.db import models


class Tresor(models.Model):
    """Genau eine Zeile (pk=1)."""

    version = models.PositiveIntegerField(default=1)  # steigt mit jedem neuen Tresorschlüssel
    notfall_schluessel = models.TextField()  # Tresorschlüssel, verpackt mit dem Code
    notfall_hash = models.CharField(max_length=64)  # SHA-256 des Nachweises, den Code zu kennen
    code_ort = models.CharField(max_length=200, blank=True)  # wo der Code liegt, nie der Code
    code_geprueft_am = models.DateTimeField()
    notfallkopie_am = models.DateTimeField(null=True, blank=True)
    inhalt_geaendert_am = models.DateTimeField()
    erinnert_am = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"Tresor (Schlüssel {self.version})"


class TresorZugang(models.Model):
    """Zugang einer Person. Ohne `tresor_schluessel` wartet sie auf die Freischaltung."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="tresor_zugang"
    )
    oeffentlicher_schluessel = models.TextField()
    privater_schluessel = models.TextField()
    tresor_schluessel = models.TextField(blank=True)
    beantragt_am = models.DateTimeField(auto_now_add=True)
    freigeschaltet_am = models.DateTimeField(null=True, blank=True)
    freigeschaltet_von = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        ordering = ["beantragt_am"]

    def __str__(self):
        return f"Zugang {self.user_id}"


class TresorEintrag(models.Model):
    class Kategorie(models.TextChoices):
        EMAIL = "email", "E-Mail"
        HOSTING = "hosting", "Hosting und Code"
        DOMAIN = "domain", "Domain"
        ZAHLUNG = "zahlung", "Zahlung und Bank"
        DIENST = "dienst", "Dienst"
        SOCIAL = "social", "Social Media"
        APP = "app", "MyCID"
        SCHLUESSEL = "schluessel", "Technischer Schlüssel"
        SONSTIGES = "sonstiges", "Sonstiges"

    class ZweiterFaktor(models.TextChoices):
        JA = "ja", "Ja"
        NEIN = "nein", "Nein"
        UNMOEGLICH = "unmoeglich", "Nicht möglich"
        UNKLAR = "unklar", "Unklar"

    # Die Kennung kommt aus dem Browser : sie ist Teil der Verschlüsselung (Inhalte lassen sich
    # dadurch nicht zwischen Einträgen vertauschen).
    id = models.UUIDField(primary_key=True)
    titel = models.CharField(max_length=120)
    kategorie = models.CharField(
        max_length=12, choices=Kategorie.choices, default=Kategorie.SONSTIGES
    )
    inhalt = models.TextField()  # verschlüsselt : Benutzername, Passwort, Adresse, Codes, Notizen
    revision = models.PositiveIntegerField(default=1)
    passwort_geaendert_am = models.DateTimeField(null=True, blank=True)
    ablauf_am = models.DateField(null=True, blank=True)
    erinnert_fuer = models.CharField(max_length=20, blank=True)  # „2027-02-01:30“
    verantwortlich = models.CharField(max_length=100, blank=True)
    vertretung = models.CharField(max_length=100, blank=True)
    zweiter_faktor = models.CharField(
        max_length=10, choices=ZweiterFaktor.choices, default=ZweiterFaktor.UNKLAR
    )
    uebergeben_am = models.DateField(null=True, blank=True)
    geloescht_am = models.DateTimeField(null=True, blank=True)
    erstellt_am = models.DateTimeField(auto_now_add=True)
    geaendert_am = models.DateTimeField(auto_now=True)
    geaendert_von = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        ordering = ["titel"]

    def __str__(self):
        return self.titel


class TresorVerlauf(models.Model):
    """Frühere Fassung des verschlüsselten Inhalts."""

    eintrag = models.ForeignKey(TresorEintrag, on_delete=models.CASCADE, related_name="verlauf")
    inhalt = models.TextField()
    bis = models.DateTimeField(auto_now_add=True)
    ersetzt_von = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        ordering = ["-bis", "-pk"]

    def __str__(self):
        return f"{self.eintrag_id} bis {self.bis:%d.%m.%Y}"


class TresorLesung(models.Model):
    """Wer hat welchen Inhalt zuletzt bekommen : beim Entzug sind diese Passwörter zu ändern."""

    eintrag = models.ForeignKey(TresorEintrag, on_delete=models.CASCADE, related_name="lesungen")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    zuletzt = models.DateTimeField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["eintrag", "user"], name="tresor_lesung_eindeutig")
        ]

    def __str__(self):
        return f"{self.user_id} {self.eintrag_id}"

"""Organigramm des Vereins (30.12.2026).

`OrgaKnoten` ist der ENTWURF, den das Büro bearbeitet ; sichtbar ist nur der zuletzt
veröffentlichte `OrgaStand` (Momentaufnahme als JSON). Eine Momentaufnahme verweist auf Personen,
kopiert aber weder Namen noch Bild : Widerruf und Anonymisierung wirken dadurch sofort, auch in
alten Ständen. Name und Bild hängen an `OrgaPerson`, zusammen mit der Zustimmung."""

import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.adhesions.storage import JustificatifsStorage


def foto_pfad(instance, filename):
    return f"organigramm/{instance.pk}/{filename}"


class OrgaPerson(models.Model):
    """Eine Person im Organigramm : ein Mitglied oder (ohne Konto) nur ein Name."""

    class Sichtbarkeit(models.TextChoices):
        OFFEN = "offen", "Noch nicht entschieden"
        OEFFENTLICH = "oeffentlich", "Öffentlich"
        INTERN = "intern", "Nur angemeldete Personen"
        KEINE = "keine", "Name nicht zeigen"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    membre = models.OneToOneField(
        "membres.Membre",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="orga_person",
    )
    name = models.CharField(max_length=120, blank=True)
    # Privater Speicher : Das Bild darf ohne Zustimmung nicht über eine feste Adresse abrufbar sein.
    foto = models.ImageField(
        upload_to=foto_pfad, storage=JustificatifsStorage(), null=True, blank=True
    )
    sichtbarkeit = models.CharField(
        max_length=12, choices=Sichtbarkeit.choices, default=Sichtbarkeit.OFFEN
    )
    mit_bild = models.BooleanField(default=False)
    entschieden_am = models.DateTimeField(null=True, blank=True)
    # Nur für Personen ohne Konto : Wer im Büro die Zustimmung bestätigt hat.
    bestaetigt_von = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    angefragt_am = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "verein_orgaperson"
        constraints = [
            models.CheckConstraint(
                condition=Q(membre__isnull=False) | ~Q(name=""),
                name="orgaperson_mitglied_oder_name",
            )
        ]

    def __str__(self):
        return self.anzeigename

    @property
    def anzeigename(self) -> str:
        if self.membre_id:
            return f"{self.membre.prenom} {self.membre.nom}".strip()
        return self.name


class OrgaKnoten(models.Model):
    class Art(models.TextChoices):
        BEREICH = "bereich", "Bereich"
        AMT = "amt", "Amt"
        FREI = "frei", "Freie Stelle"

    class Ausschreibung(models.TextChoices):
        KEINE = "keine", "Nur anzeigen"
        INITIATIV = "initiativ", "Initiativbewerbung"
        GESUCH = "gesuch", "Ausschreibung"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    parent = models.ForeignKey(
        "self", on_delete=models.PROTECT, null=True, blank=True, related_name="kinder"
    )
    reihenfolge = models.PositiveIntegerField(default=0)
    art = models.CharField(max_length=10, choices=Art.choices, default=Art.AMT)
    titel_de = models.CharField(max_length=100)
    titel_fr = models.CharField(max_length=100, blank=True)
    aufgaben_de = models.JSONField(default=list, blank=True)
    aufgaben_fr = models.JSONField(default=list, blank=True)
    person = models.ForeignKey(
        OrgaPerson, on_delete=models.SET_NULL, null=True, blank=True, related_name="aemter"
    )
    vertretung = models.ForeignKey(
        OrgaPerson, on_delete=models.SET_NULL, null=True, blank=True, related_name="vertretungen"
    )
    amtszeit_von = models.DateField(null=True, blank=True)
    amtszeit_bis = models.DateField(null=True, blank=True)
    ausschreibung = models.CharField(
        max_length=10, choices=Ausschreibung.choices, default=Ausschreibung.KEINE
    )
    stelle = models.ForeignKey(
        "projets.ProjetStelle",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="orga_knoten",
    )
    # Amtszeit-Ende, an das schon erinnert wurde (eine Verlängerung erinnert neu).
    erinnert_fuer = models.DateField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "verein_orgaknoten"
        ordering = ["reihenfolge", "titel_de"]

    def __str__(self):
        return self.titel_de


class OrgaStand(models.Model):
    """Veröffentlichter Stand ; der neueste ist der sichtbare."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    nummer = models.PositiveIntegerField(unique=True)
    daten = models.JSONField(default=list)
    notiz = models.CharField(max_length=200, blank=True)
    veroeffentlicht_am = models.DateTimeField(auto_now_add=True)
    veroeffentlicht_von = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    class Meta:
        db_table = "verein_orgastand"
        ordering = ["-nummer"]

    def __str__(self):
        return f"Organigramm Stand {self.nummer}"


class UeberUnsText(models.Model):
    """Geänderter Text der Seite „Über uns“. Ohne Eintrag gilt der mitgelieferte Text der App."""

    SCHLUESSEL = (
        "titre",
        "intro",
        "geschichte_titre",
        "geschichte_text",
        "club_titre",
        "club_text",
        "kennzahl_meistertitel_valeur",
        "kennzahl_meistertitel_label",
        "kennzahl_pokalsiege_valeur",
        "kennzahl_pokalsiege_label",
        "kennzahl_caf_valeur",
        "kennzahl_caf_label",
        "werte_titre",
        "wert_leidenschaft_titre",
        "wert_leidenschaft_text",
        "wert_gemeinschaft_titre",
        "wert_gemeinschaft_text",
        "wert_kultur_titre",
        "wert_kultur_text",
        "wert_exzellenz_titre",
        "wert_exzellenz_text",
        "kontakt_titre",
        "kontakt_text",
    )

    schluessel = models.CharField(max_length=60, primary_key=True)
    de = models.TextField()
    fr = models.TextField()
    geaendert_am = models.DateTimeField(auto_now=True)
    geaendert_von = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    class Meta:
        db_table = "verein_ueberunstext"

    def __str__(self):
        return self.schluessel

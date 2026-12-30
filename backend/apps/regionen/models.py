"""Regionen (Release 26) : vom App Admin verwaltete Regionen (Bundesland → Region), Standorte
(Städte) und die Verantwortlichen, die die Regionsseite gestalten. Grundlage für regionale
Veranstaltungen und den Regionen-Wettbewerb (siehe Konzept „Regionen und Wettbewerb“)."""

import uuid

from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models

from apps.membres.models import Bundesland, Pays
from apps.projets.storage import ProjetsStorage

# Diese Kennungen sind Routen unterhalb von /regionen/ und dürfen nie als Slug einer Region dienen.
RESERVIERTE_SLUGS = {
    "personen",
    "verwaltung",
    "veranstaltungen",
    "public",
    "fan",
    "wettbewerb",
    "berichte",
}

FARBE_PRUEFUNG = RegexValidator(r"^#[0-9a-fA-F]{6}$", "Farbe im Format #RRGGBB erwartet.")


def region_banner_path(instance, filename):
    # Öffentlicher Bucket „projets“ (Bilder sind für alle angemeldeten Konten sichtbar) ;
    # `filename` wird vom Validator serverseitig neu vergeben.
    return f"regionen/{instance.pk}/banner/{uuid.uuid4()}_{filename}"


def verantwortlicher_foto_path(instance, filename):
    return f"regionen/{instance.region_id}/personen/{uuid.uuid4()}_{filename}"


def veranstaltung_bild_path(instance, filename):
    return f"regionen/{instance.region_id}/veranstaltungen/{uuid.uuid4()}_{filename}"


def beitrag_bild_path(instance, filename):
    return f"regionen/{instance.region_id}/beitraege/{uuid.uuid4()}_{filename}"


class Region(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    slug = models.SlugField(max_length=60, unique=True)
    name = models.CharField(max_length=100, unique=True)
    farbe = models.CharField(max_length=7, default="#1d4ed8", validators=[FARBE_PRUEFUNG])
    reihenfolge = models.PositiveSmallIntegerField(default=0)
    aktiv = models.BooleanField(default=True)
    beschreibung_de = models.TextField(max_length=4000, blank=True)
    beschreibung_fr = models.TextField(max_length=4000, blank=True)
    banner = models.ImageField(
        upload_to=region_banner_path, storage=ProjetsStorage(), null=True, blank=True
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["reihenfolge", "name"]
        verbose_name = "Sektor"
        verbose_name_plural = "Sektoren"

    def __str__(self):
        return self.name


class RegionPays(models.Model):
    """Ordnet ein Land außerhalb Deutschlands (z. B. Dänemark, Frankreich) genau einem Sektor zu.
    Innerhalb Deutschlands entscheidet das Bundesland (RegionLand), außerhalb das Wohnland."""

    region = models.ForeignKey(Region, on_delete=models.CASCADE, related_name="staaten")
    pays = models.CharField(max_length=2, choices=Pays.choices, unique=True)

    class Meta:
        ordering = ["pays"]

    def __str__(self):
        return f"{self.pays} → {self.region_id}"


class RegionLand(models.Model):
    """Ordnet ein Bundesland genau einer Region zu (jedes Land gehört zu höchstens einer)."""

    region = models.ForeignKey(Region, on_delete=models.CASCADE, related_name="laender")
    land = models.CharField(max_length=2, choices=Bundesland.choices, unique=True)

    class Meta:
        ordering = ["land"]

    def __str__(self):
        return f"{self.land} → {self.region_id}"


class Standort(models.Model):
    """Treffpunkt/Stadt innerhalb einer Region (z. B. Hamburg, Köln)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    region = models.ForeignKey(Region, on_delete=models.CASCADE, related_name="standorte")
    name = models.CharField(max_length=100)
    land = models.CharField(max_length=2, choices=Bundesland.choices, blank=True)
    aktiv = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["region", "name"], name="regionen_standort_name")
        ]

    def __str__(self):
        return self.name


class Verantwortlicher(models.Model):
    """Ansprechperson einer Region (optional eines Standorts). Die Vorstellungskarte gestaltet
    die Person selbst ; Kontaktdaten erscheinen nur, wenn sie hier freiwillig eingetragen sind."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    region = models.ForeignKey(Region, on_delete=models.CASCADE, related_name="verantwortliche")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="regionsverantwortung"
    )
    standort = models.ForeignKey(
        Standort, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    anzeige_name = models.CharField(max_length=100)
    funktion = models.CharField(max_length=100, blank=True)
    vorstellung = models.TextField(max_length=1000, blank=True)
    foto = models.ImageField(
        upload_to=verantwortlicher_foto_path, storage=ProjetsStorage(), null=True, blank=True
    )
    kontakt_email = models.EmailField(blank=True)
    reihenfolge = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["reihenfolge", "anzeige_name"]
        constraints = [
            models.UniqueConstraint(fields=["region", "user"], name="regionen_verantw_eindeutig")
        ]

    def __str__(self):
        return f"{self.anzeige_name} ({self.region_id})"


# Feste Auswahl an Reaktionen ; gespeichert wird die Kennung, die Oberfläche zeigt das Emoji.
REAKTIONEN = ("daumen", "herz", "feier", "applaus", "staunen")


class Beitrag(models.Model):
    """Neuigkeit oder Treffen-Rückblick auf der Regionsseite (Release 27). Keine Kommentare ;
    das Büro kann einen Beitrag ausblenden (er bleibt für Büro und Verantwortliche sichtbar)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    region = models.ForeignKey(Region, on_delete=models.CASCADE, related_name="beitraege")
    autor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    autor_name = models.CharField(max_length=100, blank=True)
    titel = models.CharField(max_length=150)
    text = models.TextField(max_length=4000)
    bild = models.ImageField(
        upload_to=beitrag_bild_path, storage=ProjetsStorage(), null=True, blank=True
    )
    ausgeblendet = models.BooleanField(default=False)
    ausgeblendet_grund = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["region", "-created_at"], name="regionen_beitrag_region")]

    def __str__(self):
        return self.titel


class Reaktion(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    beitrag = models.ForeignKey(Beitrag, on_delete=models.CASCADE, related_name="reaktionen")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    art = models.CharField(max_length=10)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["beitrag", "user", "art"], name="regionen_reaktion_eindeutig"
            )
        ]


class VeranstaltungStatus(models.TextChoices):
    ENTWURF = "entwurf", "Entwurf"
    EINGEREICHT = "eingereicht", "Eingereicht"
    VEROEFFENTLICHT = "veroeffentlicht", "Veröffentlicht"
    ZURUECKGEWIESEN = "zurueckgewiesen", "Zurückgewiesen"
    ABGESCHLOSSEN = "abgeschlossen", "Abgeschlossen"
    ABGESAGT = "abgesagt", "Abgesagt"


class Veranstaltung(models.Model):
    """Regionales Treffen (Release 28). Verantwortliche legen an und reichen ein, das Büro gibt
    frei und schließt nach dem Treffen ab ; erst die Anwesenheit abgeschlossener Treffen zählt
    später für den Wettbewerb. Bewusst getrennt vom Vereins-Veranstaltungsmodul (Beitrag, Zahlung,
    Mitgliedschaft), damit auch Konten ohne Mitgliedschaft teilnehmen können."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    region = models.ForeignKey(Region, on_delete=models.CASCADE, related_name="veranstaltungen")
    standort = models.ForeignKey(
        Standort, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    titel = models.CharField(max_length=150)
    beschreibung = models.TextField(max_length=4000, blank=True)
    datum = models.DateField()
    uhrzeit = models.TimeField(null=True, blank=True)
    ort = models.CharField(max_length=200)
    # Optionaler Google-Maps-Link (wie Evenement.lieu_maps_url) : Ziel des Links „In Google Maps
    # öffnen“ ; die Kartenvorschau entsteht im Frontend aus dem Text von `ort`.
    ort_maps_url = models.URLField(max_length=500, blank=True)
    bild = models.ImageField(
        upload_to=veranstaltung_bild_path, storage=ProjetsStorage(), null=True, blank=True
    )
    # 2026-10-23 : Eintrittsticket mit QR-Code (apps.eintritt), wie bei Evenement.ticket_aktiv.
    ticket_aktiv = models.BooleanField(default=False)
    max_teilnehmer = models.PositiveIntegerField(null=True, blank=True)
    # Nov. 2026: Treffen zu einem Spiel (z. B. gemeinsames Schauen). Datum und Uhrzeit folgen dem
    # Spielplan, solange das Spiel verknüpft ist (siehe spielverknuepfung.py). `spiel_stand` merkt
    # den zuletzt gemeldeten Spielstatus, damit eine Absage nur einmal gemeldet wird.
    spiel = models.ForeignKey(
        "communaute.RencontreCalendrier",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="sektor_veranstaltungen",
    )
    spiel_stand = models.CharField(max_length=20, blank=True)
    status = models.CharField(
        max_length=20, choices=VeranstaltungStatus.choices, default=VeranstaltungStatus.ENTWURF
    )
    ablehngrund = models.CharField(max_length=200, blank=True)
    erstellt_von = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    ersteller_name = models.CharField(max_length=100, blank=True)
    eingereicht_am = models.DateTimeField(null=True, blank=True)
    entschieden_von = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    veroeffentlicht_am = models.DateTimeField(null=True, blank=True)
    abgeschlossen_am = models.DateTimeField(null=True, blank=True)
    erinnert_am = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["datum", "uhrzeit", "created_at"]
        indexes = [
            models.Index(fields=["region", "status", "datum"], name="regionen_veranst_region")
        ]

    def __str__(self):
        return f"{self.titel} ({self.datum})"


class Teilnahme(models.Model):
    """Anmeldung eines Kontos zu einem regionalen Treffen ; `anwesend` setzen die Verantwortlichen
    nach dem Treffen (Häkchen)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    veranstaltung = models.ForeignKey(
        Veranstaltung, on_delete=models.CASCADE, related_name="teilnahmen"
    )
    # Leer : Name nach Ablauf der Frist entfernt (apps.datenschutz.fristen).
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.CASCADE, related_name="+"
    )
    anwesend = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["veranstaltung", "user"], name="regionen_teilnahme_eindeutig"
            )
        ]


class FanProfil(models.Model):
    """Fan-Konto (Release 29) : Konto ohne Mitgliedschaft. Gespeichert wird nur, was für Region,
    Anmeldung und Anrede nötig ist ; die Mitgliedsfiche (`Membre`) entsteht erst mit dem
    Mitgliedsantrag. Das Profil bleibt danach erhalten, damit die Region den Neumitglied-Bonus
    (Release 30) erhält."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="fan_profil"
    )
    prenom = models.CharField(max_length=100)
    nom = models.CharField(max_length=100)
    pays = models.CharField(max_length=2, choices=Pays.choices, default=Pays.ALLEMAGNE)
    land_de = models.CharField(max_length=2, choices=Bundesland.choices, blank=True)
    standort = models.ForeignKey(
        Standort, null=True, blank=True, on_delete=models.SET_NULL, related_name="fans"
    )
    datenschutz_am = models.DateTimeField()
    datenschutz_fassung = models.CharField(max_length=20, blank=True)
    mitgliedsantrag_am = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Fan-Profil"
        verbose_name_plural = "Fan-Profile"

    def __str__(self):
        return f"{self.prenom} {self.nom}".strip()


class Saison(models.Model):
    """Wettbewerbssaison (Release 30). Saisons überschneiden sich nicht. Nach dem Ende friert der
    App Admin die Rangliste ein ; sie bleibt dann als Momentaufnahme erhalten („Ewige Tabelle“).
    Der Preis ist Freitext und nicht technisch gekoppelt."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=100, unique=True)
    start = models.DateField()
    ende = models.DateField()
    preis = models.TextField(max_length=500, blank=True)
    eingefroren_am = models.DateTimeField(null=True, blank=True)
    rangliste_eingefroren = models.JSONField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-start"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(ende__gte=models.F("start")), name="regionen_saison_zeitraum"
            )
        ]

    def __str__(self):
        return self.name


class WettbewerbEinstellung(models.Model):
    """Punkte-Regeln (genau eine Zeile) ; der App Admin stellt sie ein."""

    id = models.SmallIntegerField(primary_key=True, default=1, editable=False)
    punkte_veranstaltung = models.PositiveSmallIntegerField(default=50)
    punkte_anwesend = models.PositiveSmallIntegerField(default=2)
    max_anwesende = models.PositiveSmallIntegerField(default=25)
    punkte_erstteilnehmer = models.PositiveSmallIntegerField(default=3)
    punkte_neumitglied = models.PositiveSmallIntegerField(default=20)
    max_treffen_monat = models.PositiveSmallIntegerField(default=8)

    class Meta:
        verbose_name = "Wettbewerb-Einstellung"
        verbose_name_plural = "Wettbewerb-Einstellungen"

    @classmethod
    def holen(cls) -> "WettbewerbEinstellung":
        return cls.objects.get_or_create(pk=1)[0]


class PunkteGrund(models.TextChoices):
    VERANSTALTUNG = "veranstaltung", "Treffen durchgeführt"
    ANWESENHEIT = "anwesenheit", "Anwesende"
    ERSTTEILNEHMER = "erstteilnehmer", "Erstteilnehmer"
    NEUMITGLIED = "neumitglied", "Neumitglied aus Fan-Konto"
    KORREKTUR = "korrektur", "Korrektur durch das Büro"


class PunkteEintrag(models.Model):
    """Eine Zeile im Punkte-Journal. Einträge werden nie geändert oder gelöscht ; Korrekturen sind
    neue Einträge mit Begründung. `schluessel` macht die automatische Buchung wiederholbar.
    Personen werden nicht gespeichert, nur ihre Anzahl."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    saison = models.ForeignKey(Saison, on_delete=models.PROTECT, related_name="eintraege")
    region = models.ForeignKey(Region, on_delete=models.PROTECT, related_name="punkte")
    grund = models.CharField(max_length=20, choices=PunkteGrund.choices)
    punkte = models.IntegerField()
    anzahl = models.PositiveSmallIntegerField(null=True, blank=True)
    veranstaltung = models.ForeignKey(
        Veranstaltung, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    datum = models.DateField()
    schluessel = models.CharField(max_length=80, unique=True, null=True, blank=True)
    begruendung = models.CharField(max_length=300, blank=True)
    erstellt_von = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["saison", "region"], name="regionen_punkte_saison")]

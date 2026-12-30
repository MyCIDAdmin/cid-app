"""
Modèles — app evenements.

R1 P1 — CRUD événements, inscriptions, covoiturage (FDD §3.4 périmètre, RICEFW
F-005/F-006/F-007, R-004, W-004/W-005).

Périmètre de ce module (Phase 2A, CLAUDE.md §7 — modèles + API uniquement) :
  - Evenement : créé/publié par le Bureau Admin+ (FDD §2.2), consultable par tout membre
    authentifié une fois publié.
  - Inscription : un membre s'inscrit à un événement (places, régime alimentaire,
    remarques) — capacité vérifiée et décrémentée atomiquement (SELECT FOR UPDATE, même
    principe que le stock boutique) pour éviter toute survente en cas de requêtes
    concurrentes. Le montant est toujours recalculé côté serveur (CLAUDE.md §8) :
    montant = evenement.cout * places, jamais fait confiance au frontend.
  - Covoiturage / ReservationCovoiturage : un membre propose un trajet (éventuellement
    rattaché à un événement), d'autres le rejoignent — places disponibles décrémentées
    du même principe atomique.
  - Rappels Celery Beat J-3/J-1 (W-005) et emails d'invitation (W-004) sont implémentés en
    Phase 2B — voir tasks.py. Rapport d'activité (R-004) et pages React restent hors
    périmètre (Phase 2B suite/apps.stats pour R-004, voir CLAUDE.md §7).
"""

import uuid
from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models
from django.utils.translation import gettext_lazy as _

from .storage import EvenementsStorage


class TypeEvenement(models.TextChoices):
    """Mockup #pg-admin-events — liste déroulante "Type"."""

    DEPLACEMENT = "deplacement", _("Déplacement")
    FETE = "fete", _("Fête / Rassemblement")
    CONFERENCE = "conference", _("AMA / Conférence")
    TOURNOI = "tournoi", _("Tournoi")
    AG = "ag", _("Assemblée Générale")


class StatutEvenement(models.TextChoices):
    """Mockup : bouton "Publier l'événement" — un événement est d'abord en brouillon
    (visible seulement au Bureau Admin+), publié pour devenir visible à tous, ou annulé."""

    BROUILLON = "brouillon", _("Brouillon")
    PUBLIE = "publie", _("Publié")
    ANNULE = "annule", _("Annulé")


class RegimeAlimentaire(models.TextChoices):
    """Mockup #m-inscription — sélecteur "Régime alimentaire"."""

    AUCUN = "aucun", _("Aucun")
    # Neutral statt „Halal“ : die Angabe soll nichts über die Religion sagen (Art. 9 DSGVO).
    OHNE_SCHWEIN = "ohne_schwein", _("Sans porc")
    VEGETARIEN = "vegetarien", _("Végétarien")


def evenement_image_upload_path(instance, filename):
    """Même principe que projets.models.projet_image_upload_path : le fichier passé ici est
    déjà celui produit par valider_et_reencoder_photo (nom UUID, ré-encodé), ce préfixe
    supplémentaire évite seulement toute collision entre événements dans le bucket."""
    return f"kachel/{instance.id}/{uuid.uuid4()}_{filename}"


class Evenement(models.Model):
    """Événement associatif (déplacement, fête, conférence...) — FDD §3.4, F-005."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    titre = models.CharField(max_length=200)
    type_evenement = models.CharField(max_length=20, choices=TypeEvenement.choices)
    # Contient désormais du HTML, saisi via l'éditeur riche type Word côté AdminEventsPage
    # (demande utilisateur du 2026-09-27, point 11.3) — même principe que
    # apps.projets.Projet.description_html/apps.adhesions.CampagneAdhesion.description, sans
    # sanitization HTML côté serveur (contenu réservé au Bureau Admin+, jamais à un membre
    # normal — voir EvenementPermission). Les emails texte brut qui l'interpolent (voir tasks.py)
    # suppriment les balises via strip_tags avant envoi.
    description = models.TextField()

    date_evenement = models.DateField()
    heure = models.TimeField(null=True, blank=True)
    # Demande utilisateur du 2026-10-06 (point 2.4) : fin optionnelle (date et/ou heure) — vide =
    # événement ponctuel comme avant.
    date_fin = models.DateField(null=True, blank=True)
    heure_fin = models.TimeField(null=True, blank=True)
    # Point 2.3 : date limite de paiement de la participation ; passée sans paiement, un rappel
    # email est envoyé (voir tasks.envoyer_rappels_paiement_evenements).
    date_limite_paiement = models.DateField(
        null=True,
        blank=True,
        help_text=_("Date limite pour régler la participation. Vide = pas d'échéance."),
    )
    lieu = models.CharField(max_length=255, help_text=_("Stade/salle, ville, adresse complète."))
    point_rdv = models.CharField(max_length=255, blank=True)
    # Demande utilisateur du 2026-09-27, point 11.2 "Maps-Link für den Ort + Vorschau + Adresse
    # anzeigen" : lien Google Maps saisi par l'admin (souvent un lien "partager", parfois un
    # lien court share.google/...), utilisé côté frontend uniquement comme cible du lien
    # cliquable "Ouvrir dans Google Maps" — la vignette d'aperçu est générée depuis `lieu`
    # (texte), jamais depuis ce lien (souvent bloqué en iframe par Google, voir
    # frontend/src/components/ui/MapsApercu.tsx).
    lieu_maps_url = models.URLField(max_length=500, blank=True)

    # Demande utilisateur du 2026-09-27, point 11.1 "Bild für Veranstaltungs-Kachel hochladen" —
    # même principe que Projet.image (bucket dédié EvenementsStorage, validation MIME/re-encodage
    # via valider_et_reencoder_photo dans EvenementSerializer.validate_image, CLAUDE.md §8).
    image = models.ImageField(
        upload_to=evenement_image_upload_path,
        storage=EvenementsStorage(),
        null=True,
        blank=True,
        help_text=_("Image affichée sur la kachel de l'événement (page d'accueil publique)."),
    )

    places_max = models.PositiveIntegerField(
        null=True, blank=True, help_text=_("Vide = pas de limite de capacité.")
    )
    gratuit = models.BooleanField(default=False)
    cout = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
        help_text=_("Ignoré (toujours 0) si gratuit=True — voir Evenement.save()."),
    )

    # Demande utilisateur du 2026-10-05 (point 3) : un non-membre connecté peut participer aux
    # événements visible_public et paie ce tarif. Vide = même tarif que `cout`.
    cout_non_membre = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0.00"))],
        help_text=_("Tarif non-membre. Vide = identique au tarif membre (cout)."),
    )
    # --- Begleitpersonen / accompagnants (demande utilisateur du 2026-09-25, module
    # "Veranstaltungsverwaltung" : "Begleitpersonen definieren (Anzahl, ob sie zahlen, Preis —
    # Erwachsene/Kinder mit Altersgrenze)"). Réponse à la question de clarification posée avant
    # ce module : 2 paliers fixes adulte/enfant (pas de tarification par âge individuel), avec
    # une limite d'âge configurable par événement (défaut 12 ans). Indépendant de gratuit/cout
    # (qui restent le tarif du membre lui-même) — un événement gratuit pour le membre peut très
    # bien facturer ses accompagnants, et inversement. Voir Inscription.montant_accompagnants
    # pour le calcul, jamais fait confiance au frontend (CLAUDE.md §8).
    accompagnants_payants = models.BooleanField(
        default=False,
        help_text=_(
            "Si activé, un accompagnant inscrit avec un membre est facturé au tarif "
            "adulte/enfant ci-dessous. Sinon toujours gratuit, quels que soient ces tarifs."
        ),
    )
    prix_accompagnant_adulte = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
        help_text=_("Ignoré si accompagnants_payants=False."),
    )
    prix_accompagnant_enfant = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
        help_text=_("Ignoré si accompagnants_payants=False."),
    )
    age_limite_accompagnant_enfant = models.PositiveSmallIntegerField(
        default=12,
        validators=[MinValueValidator(1)],
        help_text=_(
            "Âge strictement inférieur à cette limite = tarif enfant (purement indicatif côté "
            "formulaire d'inscription, qui ne demande que des décomptes adulte/enfant, jamais "
            "l'âge exact de chaque accompagnant)."
        ),
    )

    organisateur = models.ForeignKey(
        "membres.Membre",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="evenements_organises",
    )
    # 2026-10-23 : Eintrittsticket mit QR-Code (apps.eintritt). Optional je Veranstaltung ; bei
    # bestätigter Anmeldung entsteht das Ticket und geht per Mail (PDF) und, falls verbunden,
    # per Telegram an die Person — so ist es auch ohne Netz am Einlass verfügbar.
    ticket_aktiv = models.BooleanField(
        default=False,
        help_text=_("Bestätigte Anmeldungen erhalten ein Eintrittsticket mit QR-Code."),
    )
    statut = models.CharField(
        max_length=20, choices=StatutEvenement.choices, default=StatutEvenement.BROUILLON
    )

    # Startseite publique façon mycid.org/events (demande utilisateur du 2026-09-26) : un
    # événement publié reste par défaut réservé aux membres connectés (comportement
    # historique inchangé) — seul un événement explicitement coché ici par le Bureau Admin+
    # apparaît aussi dans l'onglet "Veranstaltungen" public/anonyme. Ne change jamais
    # `statut` : un événement en brouillon n'est jamais public même si ce champ est True
    # (voir EvenementViewSet.get_queryset, qui filtre toujours d'abord sur statut=PUBLIE).
    visible_public = models.BooleanField(
        default=False,
        help_text=_(
            "Si activé, cet événement (une fois publié) est aussi visible sur la page "
            "d'accueil publique, pour les visiteurs non connectés et les non-membres."
        ),
    )

    created_by = models.ForeignKey(
        "membres.Membre",
        on_delete=models.PROTECT,
        related_name="evenements_crees",
        help_text=_("Traçabilité — SCD §7."),
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "evenements"
        verbose_name = _("Événement")
        verbose_name_plural = _("Événements")
        ordering = ["date_evenement", "heure"]
        indexes = [
            models.Index(fields=["statut", "date_evenement"]),
            models.Index(fields=["type_evenement"]),
        ]

    def __str__(self):
        return f"{self.titre} ({self.date_evenement})"

    def cout_pour(self, est_membre: bool) -> Decimal:
        """Tarif par place selon le statut (point 3, 2026-10-05) — recalculé côté serveur."""
        if self.gratuit:
            return Decimal("0.00")
        if est_membre or self.cout_non_membre is None:
            return self.cout
        return self.cout_non_membre

    def save(self, *args, **kwargs):
        if self.gratuit:
            self.cout = Decimal("0.00")
        super().save(*args, **kwargs)

    @property
    def places_reservees(self) -> int:
        """Somme des places des inscriptions actives (ni annulée) — jamais mise en cache,
        toujours recalculée pour rester exacte malgré des annulations concurrentes. Inclut les
        accompagnants (Begleitpersonen) : ils occupent physiquement une place à l'événement au
        même titre que le membre inscrit (décision d'interprétation, module
        "Veranstaltungsverwaltung" du 2026-09-25 — le champ places_max représente la capacité
        physique du lieu)."""
        total = self.inscriptions.exclude(statut__in=STATUTS_SANS_PLACE).aggregate(
            total=models.Sum(
                models.F("places")
                + models.F("nombre_accompagnants_adultes")
                + models.F("nombre_accompagnants_enfants")
            )
        )["total"]
        return total or 0

    @property
    def places_restantes(self) -> int | None:
        if self.places_max is None:
            return None
        return max(self.places_max - self.places_reservees, 0)


class StatutInscription(models.TextChoices):
    EN_ATTENTE_PAIEMENT = "en_attente_paiement", _("En attente de paiement")
    CONFIRMEE = "confirmee", _("Confirmée")
    ANNULEE = "annulee", _("Annulée")
    # 2026-10-20 : Warteliste — Veranstaltung voll; die Person rückt automatisch nach, sobald ein
    # Platz frei wird (siehe services.warteliste_nachruecken). Belegt KEINEN Platz.
    LISTE_ATTENTE = "liste_attente", _("Liste d'attente")


#: Statuts qui ne comptent pas dans la capacité (places_reservees) ni dans les statistiques.
STATUTS_SANS_PLACE = (StatutInscription.ANNULEE, StatutInscription.LISTE_ATTENTE)


class Inscription(models.Model):
    """
    Inscription d'un membre à un événement — FDD F-006. Une seule ligne par (événement,
    membre) : re-soumettre le formulaire met à jour la même inscription plutôt que d'en
    créer une seconde (même convention que Souscription en adhésions).
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    evenement = models.ForeignKey(Evenement, on_delete=models.CASCADE, related_name="inscriptions")
    # Leer : Name nach Ablauf der Frist entfernt (apps.datenschutz.fristen), die Zahlen bleiben.
    membre = models.ForeignKey(
        "membres.Membre",
        null=True,
        on_delete=models.PROTECT,
        related_name="inscriptions_evenements",
    )

    places = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    regime_alimentaire = models.CharField(
        max_length=20, choices=RegimeAlimentaire.choices, default=RegimeAlimentaire.AUCUN
    )
    remarques = models.TextField(blank=True)

    # --- Begleitpersonen / accompagnants — décomptes par palier (adulte/enfant), jamais l'âge
    # individuel de chaque accompagnant (voir Evenement.age_limite_accompagnant_enfant : la
    # limite n'est qu'une indication affichée au membre lors de l'inscription). Valeurs par
    # défaut à 0 — rétrocompatible avec les inscriptions existantes.
    nombre_accompagnants_adultes = models.PositiveSmallIntegerField(default=0)
    nombre_accompagnants_enfants = models.PositiveSmallIntegerField(default=0)

    rappel_paiement_envoye_le = models.DateField(
        null=True,
        blank=True,
        help_text=_("Idempotence du rappel de paiement (un seul rappel par inscription)."),
    )

    # 2026-10-20 : Zahlungsfrist (Standard 2 Tage, zentral einstellbar) bei begrenzten
    # Veranstaltungen — ohne Zahlung bis dahin wird die Anmeldung storniert, der Platz frei und die
    # Warteliste rückt nach (services.unbezahlte_stornieren / warteliste_nachruecken).
    zahlungsfrist_bis = models.DateTimeField(null=True, blank=True)
    frist_erinnerung_gesendet_am = models.DateTimeField(
        null=True, blank=True, help_text=_("Idempotence de la relance 24 h avant l'échéance.")
    )
    warteliste_seit = models.DateTimeField(
        null=True, blank=True, help_text=_("Ordre d'arrivée sur la liste d'attente (FIFO).")
    )

    montant_paye = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
        help_text=_(
            "Recalculé côté serveur = evenement.cout * places + montant_accompagnants "
            "(CLAUDE.md §8)."
        ),
    )
    statut = models.CharField(
        max_length=20, choices=StatutInscription.choices, default=StatutInscription.CONFIRMEE
    )

    cotisation = models.ForeignKey(
        "cotisations.Cotisation",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="inscription_evenement",
        help_text=_("Écriture de paiement liée, une fois l'inscription payante réglée."),
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "evenements_inscriptions"
        verbose_name = _("Inscription")
        verbose_name_plural = _("Inscriptions")
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["evenement", "membre"], name="une_seule_inscription_par_membre_evenement"
            )
        ]
        indexes = [models.Index(fields=["evenement", "statut"])]

    def __str__(self):
        return f"{self.membre} — {self.evenement.titre}"

    @property
    def montant_accompagnants(self) -> Decimal:
        """Montant dû pour les accompagnants — 0 si evenement.accompagnants_payants=False,
        sinon nombre_accompagnants_adultes * prix_accompagnant_adulte + (idem enfants).
        Toujours recalculé côté serveur, jamais fait confiance au frontend (CLAUDE.md §8)."""
        if not self.evenement.accompagnants_payants:
            return Decimal("0.00")
        return (
            self.evenement.prix_accompagnant_adulte * self.nombre_accompagnants_adultes
            + self.evenement.prix_accompagnant_enfant * self.nombre_accompagnants_enfants
        )


class Covoiturage(models.Model):
    """Trajet proposé par un membre — FDD F-007, éventuellement rattaché à un événement."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    conducteur = models.ForeignKey(
        "membres.Membre", on_delete=models.CASCADE, related_name="trajets_proposes"
    )
    evenement = models.ForeignKey(
        Evenement,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="trajets_covoiturage",
    )

    depart = models.CharField(max_length=255)
    destination = models.CharField(max_length=255)
    date_trajet = models.DateField()
    heure_trajet = models.TimeField()
    lieu_rendez_vous = models.CharField(
        max_length=255,
        blank=True,
        help_text=_(
            "Point de rendez-vous fixé par le conducteur pour l'ensemble du trajet (« "
            "Treffpunkt », signalé par un utilisateur — 2026-09-25) — distinct du point de "
            "prise en charge propre à chaque passager (voir "
            "ReservationCovoiturage.point_prise_en_charge)."
        ),
    )
    # Demande utilisateur du 2026-09-27, point 12.1 "Maps-Link für Treffpunkt + Adresse
    # anzeigen" — même principe que Evenement.lieu_maps_url : lien cliquable uniquement,
    # jamais utilisé pour générer la vignette d'aperçu (générée depuis lieu_rendez_vous).
    lieu_rendez_vous_maps_url = models.URLField(max_length=500, blank=True)

    places_disponibles = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    prix_par_place = models.DecimalField(
        max_digits=6,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0.00"))],
        help_text=_("Vide = trajet gratuit."),
    )
    vehicule = models.CharField(max_length=100, blank=True)
    remarques = models.TextField(
        blank=True,
        help_text=_(
            "Description / remarque libre laissée par le conducteur à la création du trajet "
            "(demande utilisateur 2026-09-25, « Beschreibung / Anmerkung erfassen ») — ex. "
            "arrêts prévus en route, préférences (non-fumeur, musique), bagages acceptés. "
            "Distincte de lieu_rendez_vous (point de RDV structuré) : texte libre affiché tel "
            "quel aux passagers potentiels avant qu'ils ne rejoignent le trajet."
        ),
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "evenements_covoiturages"
        verbose_name = _("Covoiturage")
        verbose_name_plural = _("Covoiturages")
        ordering = ["date_trajet", "heure_trajet"]
        indexes = [models.Index(fields=["date_trajet"])]

    def __str__(self):
        return f"{self.depart} → {self.destination} ({self.date_trajet})"

    @property
    def places_reservees(self) -> int:
        total = self.reservations.exclude(statut=StatutReservationCovoiturage.ANNULEE).aggregate(
            total=models.Sum("places_reservees")
        )["total"]
        return total or 0

    @property
    def places_restantes(self) -> int:
        return max(self.places_disponibles - self.places_reservees, 0)


class StatutReservationCovoiturage(models.TextChoices):
    CONFIRMEE = "confirmee", _("Confirmée")
    ANNULEE = "annulee", _("Annulée")


class ReservationCovoiturage(models.Model):
    """Un membre rejoint un trajet de covoiturage proposé — FDD F-007 (mockup #m-rejoindre)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    trajet = models.ForeignKey(Covoiturage, on_delete=models.CASCADE, related_name="reservations")
    membre = models.ForeignKey(
        "membres.Membre", on_delete=models.PROTECT, related_name="reservations_covoiturage"
    )

    places_reservees = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    point_prise_en_charge = models.CharField(max_length=255, blank=True)
    statut = models.CharField(
        max_length=20,
        choices=StatutReservationCovoiturage.choices,
        default=StatutReservationCovoiturage.CONFIRMEE,
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "evenements_reservations_covoiturage"
        verbose_name = _("Réservation covoiturage")
        verbose_name_plural = _("Réservations covoiturage")
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["trajet", "membre"], name="une_seule_reservation_par_membre_trajet"
            )
        ]

    def __str__(self):
        return f"{self.membre} — {self.trajet}"

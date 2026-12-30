"""
Modèles — app cotisations.

R1 P0 — Cotisations & Paiements (FDD §3.2, RICEFW F-004/F-015/F-016/W-001/W-002).

Périmètre de ce module (AHM-15, révisé par AHM-53) :
  - Cotisation est un registre d'écritures financières « append-only » : une fois créée, elle
    n'est plus modifiée par l'API (pas de PUT/PATCH/DELETE exposés — voir views.py), à une
    exception volontaire près : l'action `marquer_payee` (AHM-53) permet au Directeur
    Financier/Admin de confirmer manuellement un paiement reçu hors ligne (virement SEPA,
    chèque, espèces) pour une cotisation restée en_attente/echouee — il n'y a toujours pas de
    passerelle de paiement réelle (AHM-46) pour déclencher cette confirmation automatiquement.
  - Le stepper de paiement (mockup #pg-cotisation, RICEFW F-004) simule les étapes 1 (article) et
    2 (mode de paiement) uniquement côté client ; l'étape 3 (confirmation) envoie un unique POST
    (W-002 : "POST /cotisations/ avec statut=paye"). Depuis AHM-53, ce statut transmis par le
    client n'est plus jamais fait confiance pour ce flux en libre-service : quel que soit le mode
    de paiement choisi (carte, virement SEPA, PayPal), CotisationViewSet.perform_create impose
    statut=en_attente à la création, aucune passerelle réelle ne pouvant confirmer le paiement.
    Le paiement doit ensuite être confirmé par le Directeur Financier/Admin via `marquer_payee`
    avant qu'une référence de transaction ou un reçu PDF (AHM-17) n'existent. Exception : la
    saisie pour le compte d'un AUTRE membre par le Directeur Financier/Admin (F-015, un membre du
    staff qui constate une transaction déjà reçue, ex. espèces en main propre) conserve le statut
    transmis par le client.
  - Le montant final n'est jamais fait confiance au frontend (CLAUDE.md §8) : pour les types
    d'article au tarif fixe de l'association (cotisation annuelle, frais d'adhésion), le serializer
    recalcule le montant et le libellé côté serveur — voir MONTANTS_CATALOGUE ci-dessous.
  - `saisie_par` distingue une écriture en libre-service (le membre paie sa propre cotisation,
    `saisie_par` vide) d'une transaction ajoutée manuellement par le Directeur Financier/Admin
    pour le compte d'un autre membre (RICEFW F-015 "Ajouter une transaction (DG)").
  - RelanceCotisation (AHM-18, RICEFW W-001) journalise les relances email envoyées aux membres
    actifs sans cotisation payée pour l'année N — voir apps.cotisations.tasks pour le pipeline
    Celery Beat. Sert aussi de verrou d'idempotence (contrainte unique) : un même membre ne peut
    pas recevoir deux fois la même relance pour la même année, même si la tâche est rejouée. La
    notification in-app prévue par W-001 (étape 5) est différée à la Phase 2B avec le reste de
    apps.notifications (CLAUDE.md §7) — ce module ne couvre que l'email.
  - ConfigurationRelance (AHM-54, suite retour utilisateur sur AHM-18) permet au Directeur
    Financier/Admin de définir, année de cotisation par année de cotisation, la date d'échéance
    utilisée pour calculer les 3 checkpoints (J-30/J-7/J+1) — voir
    apps.cotisations.tasks._checkpoints_du_jour. Seule la date pivot est configurable, pas les
    décalages eux-mêmes. Une année sans ligne ici retombe sur le comportement historique
    (échéance au 1er janvier de cette année), pour ne rien casser en production tant que le
    Directeur Financier n'a pas explicitement configuré l'année en cours.
  - ArticleCatalogue (ajouté le 2026-09-17, demande utilisateur : "Artikeln / Elemente bei
    Cotisation müssen vom APP-Admin verwaltbar sein (Anlegen / Aktualisieren / Deaktivieren)") —
    décision actée avec l'utilisateur : ces articles s'ajoutent aux 4 types fixes de TypeArticle
    ci-dessous, ils ne les remplacent jamais. Un membre peut souscrire librement à n'importe quel
    article actif de ce catalogue (ex. "Beitrag Unterstützer") au même titre qu'une cotisation
    annuelle — voir TypeArticle.AUTRE et Cotisation.article_catalogue. Réservé à l'Administrateur
    App (Role.SUPER_ADMIN) — décision actée avec l'utilisateur, littéralement "APP-Admin".
    `actif=False` retire l'article de la sélection pour tout nouveau paiement sans jamais toucher
    aux Cotisation déjà enregistrées qui le référencent (jamais de suppression physique — voir
    on_delete=PROTECT ci-dessous, pas d'action DELETE exposée côté API : "Deaktivieren", jamais
    "Löschen").
  - `ArticleCatalogue.type_fixe` (ajouté le 2026-09-17, suite au retour "die bestehende [Cotisation
    annuelle/Frais d'adhésion] müssen auch verwaltbar sein") : les tarifs de cotisation/adhésion ne
    sont plus un dict Python figé (MONTANTS_CATALOGUE ci-dessous ne sert plus que de valeur de
    repli défensive) — ils vivent désormais dans CE MÊME catalogue, comme deux lignes techniques
    seedées une fois par la migration 0006 et identifiées par `type_fixe` (jamais créées/renommées
    via l'API : champ en lecture seule, voir ArticleCatalogueSerializer). Décision actée avec
    l'utilisateur (AskUserQuestion du 2026-09-17) : seuls cotisation/adhésion (tarif fixe) sont
    concernés, pas "don" (montant libre, rien à administrer) ; et ces deux lignes sont aussi
    désactivables que les articles personnalisés (`actif=False` masque le type dans le stepper et
    fait échouer toute nouvelle tentative de paiement de ce type — voir CotisationSerializer.
    validate, montant_catalogue/article_catalogue_fixe_actif ci-dessous). Seul le montant (et
    l'activation) de ces deux lignes est modifiable ; leur libellé reste ignoré en écriture (voir
    ArticleCatalogueSerializer.update) — l'intitulé affiché aux membres reste piloté par les clés
    i18n existantes (cotisations.json), pas par ce champ, pour ne pas casser la traduction FR/DE.
"""

import uuid
from decimal import Decimal

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from encrypted_model_fields.fields import EncryptedCharField

from apps.adhesions.storage import JustificatifsStorage


class TypeArticle(models.TextChoices):
    """Article payé — FDD §3.2 étape 1 "Sélection" du stepper."""

    COTISATION = "cotisation", _("Cotisation annuelle")
    ADHESION = "adhesion", _("Frais d'adhésion")
    EVENEMENT = "evenement", _("Événement")
    DON = "don", _("Don libre")
    # Ajouté le 2026-09-17 — voir ArticleCatalogue ci-dessous : un article personnalisé créé par
    # l'App-Admin, jamais un 5e tarif fixe géré par MONTANTS_CATALOGUE.
    AUTRE = "autre", _("Article personnalisé")
    # Ajouté le 2026-09-21 (retour utilisateur : "Füge noch einen Artikeltyp 'anders' mit einem
    # Freitextfeld hinzu") — même mécanique que DON (libellé/montant libres, saisis par le
    # Directeur Financier/Admin, voir CotisationSerializer.validate qui les traite déjà tous les
    # deux dans la même branche générique), mais sémantiquement distinct : DON reste réservé à un
    # don volontaire à l'association, AUTRE_LIBRE couvre tout le reste (remboursement, article
    # ponctuel non catalogué...). Uniquement proposé côté saisie manuelle (Directeur
    # Financier/Admin) — jamais dans le stepper libre-service, voir TypeArticleStepper côté
    # frontend.
    AUTRE_LIBRE = "autre_libre", _("Autre (libre)")
    # Ajouté le 2026-09-22 (demande utilisateur : module "Projets & Aktionen", point 2 "Es
    # muss möglich sein freie Beiträge pro Projekt zu zahlen") — même mécanique que DON
    # (montant libre, saisi par le membre ou en son nom par le Directeur Financier/Admin,
    # voir CotisationSerializer.validate), mais toujours lié à un projet précis via le champ
    # `projet` ci-dessous. Disponible en libre-service ET en saisie manuelle, à la différence
    # de AUTRE_LIBRE — voir apps.projets.models.Projet.cagnote_active/echeance_depassee pour
    # les règles qui en conditionnent la disponibilité.
    PROJET = "projet", _("Contribution à un projet")


class ModePaiement(models.TextChoices):
    """Mode de paiement — FDD §3.2 étape 2, mockup #pg-cotisation (pm-opt).

    ESPECES ajouté le 2026-09-21 (retour utilisateur : "Es soll möglich sein eine Zahlung als
    Barzahlung einzutragen") — jamais proposé en libre-service (le stepper membre, mockup
    #pg-cotisation, ne propose que carte/virement_sepa/paypal, voir CotisationStepperPage) ni en
    ligne (absent de MODES_PAIEMENT_EN_LIGNE côté views.py) : uniquement utilisable par le
    Directeur Financier/Admin, soit pour confirmer un paiement déjà en_attente
    (`marquer_payee`/`changer_statut`, ex. le membre avait annoncé un virement mais a finalement
    payé en main propre), soit pour enregistrer directement une nouvelle transaction déjà reçue
    en espèces pour le compte d'un membre (F-015, saisie_par renseigné — voir
    CotisationViewSet.perform_create)."""

    CARTE = "carte", _("Carte bancaire")
    VIREMENT_SEPA = "virement_sepa", _("Virement SEPA")
    PAYPAL = "paypal", _("PayPal")
    ESPECES = "especes", _("Espèces")


class StatutCotisation(models.TextChoices):
    EN_ATTENTE = "en_attente", _("En attente")
    PAYEE = "payee", _("Payée")
    ECHOUEE = "echouee", _("Échouée")
    REMBOURSEE = "remboursee", _("Remboursée")
    ANNULEE = "annulee", _("Annulée")


# Tarifs fixes de l'association (FDD §3.2) — ne sert plus que de valeur de repli défensive pour
# montant_catalogue() ci-dessous (cas où la ligne ArticleCatalogue.type_fixe correspondante
# n'existe pas encore, ex. avant la migration 0006 de seed) : la source de vérité normale est
# désormais ArticleCatalogue (voir docstring de module, "type_fixe"). "evenement" (pas encore de
# modèle Evenement pour porter un prix — à revisiter en Phase 2A) et "don" (montant libre par
# définition) restent hors catalogue, au montant transmis par le client.
MONTANTS_CATALOGUE = {
    TypeArticle.COTISATION: Decimal("45.00"),
    TypeArticle.ADHESION: Decimal("15.00"),
}

# Types éligibles à ArticleCatalogue.type_fixe — uniquement les 2 tarifs fixes, jamais "don"
# (montant libre, rien à administrer) ni "evenement"/"autre" (décision actée avec l'utilisateur,
# AskUserQuestion du 2026-09-17).
TYPES_FIXES_CATALOGABLES = [TypeArticle.COTISATION, TypeArticle.ADHESION]


class ArticleCatalogue(models.Model):
    """Article de paiement personnalisé, géré par l'Administrateur App (voir docstring de
    module) — vient s'ajouter aux 4 types fixes de TypeArticle, jamais les remplacer. Contient
    aussi, depuis le 2026-09-17, les 2 lignes techniques `type_fixe` représentant les tarifs
    cotisation/adhésion (voir docstring de module)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    libelle = models.CharField(max_length=200)
    montant = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    # Retire l'article de la sélection pour tout nouveau paiement (voir Cotisation.article_
    # catalogue, on_delete=PROTECT) — jamais de suppression physique, jamais exposé en DELETE
    # côté API (voir views.ArticleCatalogueViewSet) : "Deaktivieren", pas "Löschen".
    actif = models.BooleanField(default=True)
    # None pour un article personnalisé (cas normal) ; TypeArticle.COTISATION/ADHESION pour l'une
    # des 2 lignes techniques seedées par la migration 0006 — jamais renseigné via l'API (champ
    # en lecture seule, voir ArticleCatalogueSerializer) : voir docstring de module.
    type_fixe = models.CharField(
        max_length=20,
        choices=[(t, t.label) for t in TYPES_FIXES_CATALOGABLES],
        null=True,
        blank=True,
        unique=True,
    )

    # Beitragsaktionen (2026-10-25, demande utilisateur : "Beschreibung (Word like editor)",
    # "als wichtig markieren", "Frist", "Zielbetrag", Teilen in Social Media, Erinnerungen) —
    # voir Konzept_Beitragsaktionen.md. Tous optionnels : un article existant se comporte
    # exactement comme avant tant qu'aucun de ces champs n'est renseigné. Jamais renseignés pour
    # les 2 lignes techniques `type_fixe`.
    # HTML de l'éditeur riche, bereinigt côté serveur (apps.regionen.formattext.bereinige).
    beschreibung = models.TextField(blank=True, default="")
    dringend = models.BooleanField(default=False)
    # Dernier jour où l'on peut encore contribuer (inclus). Passé ce jour, l'article n'est plus
    # proposé pour un nouveau paiement (voir CotisationSerializer.validate).
    frist = models.DateField(null=True, blank=True)
    zielbetrag = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    # Page publique de l'action (sans connexion, jamais de noms) pour le partage sur les réseaux.
    oeffentlich = models.BooleanField(default=False)
    # Rappels automatiques aux membres (e-mail, Telegram, cloche) : désactivés par défaut, à
    # activer action par action.
    erinnerungen = models.BooleanField(default=False)
    # Mindestbetrag : `montant` ist dann nur die Untergrenze, das Mitglied darf mehr zahlen
    # (wie bei der freien Spende). Ohne Schalter gilt `montant` als fester Preis.
    betrag_erhoehbar = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "cotisations_articles_catalogue"
        verbose_name = _("Article du catalogue")
        verbose_name_plural = _("Articles du catalogue")
        ordering = ["-dringend", "libelle"]

    def __str__(self):
        return f"{self.libelle} ({self.montant} €)"

    @property
    def abgelaufen(self) -> bool:
        return self.frist is not None and self.frist < timezone.localdate()

    def fortschritt(self) -> tuple[Decimal, int]:
        """(Summe der BEZAHLTEN Beiträge, Anzahl der Beitragenden). Offene Überweisungen zählen
        nicht mit. Nutzt die Annotationen des Viewsets, wenn vorhanden (keine Abfrage je Zeile)."""
        if hasattr(self, "gesammelt_summe"):
            return Decimal(self.gesammelt_summe or 0), int(self.beitragende_zahl or 0)
        from django.db.models import Count, Sum

        agg = self.cotisations.filter(statut=StatutCotisation.PAYEE).aggregate(
            summe=Sum("montant"), anzahl=Count("membre", distinct=True)
        )
        return Decimal(agg["summe"] or 0), int(agg["anzahl"] or 0)


def montant_catalogue(type_article: str) -> Decimal:
    """Tarif actuellement configuré pour un type fixe (cotisation/adhésion) — lu depuis
    ArticleCatalogue.type_fixe (retour utilisateur du 2026-09-17). Repli sur l'ancien dict
    MONTANTS_CATALOGUE si la ligne de seed n'existe pas encore (défensif, ne devrait pas arriver
    en usage normal après la migration 0006) — ne doit jamais lever, CLAUDE.md §8 impose un
    montant recalculé côté serveur pour toute cotisation créée.

    Ce repli ne s'applique qu'ici (montant nominal de référence pour tasks.py/apps.stats, appelés
    indépendamment de l'activation) — la disponibilité réelle du type de paiement dans le stepper
    est décidée par article_catalogue_fixe_actif() ci-dessous, qui est elle fail-CLOSED depuis le
    2026-09-17 (voir sa docstring) : une ligne absente y est désormais "indisponible", pas
    "disponible au tarif par défaut"."""
    article = ArticleCatalogue.objects.filter(type_fixe=type_article).first()
    if article is not None:
        return article.montant
    return MONTANTS_CATALOGUE[type_article]


def article_catalogue_fixe_actif(type_article: str) -> bool:
    """True si le type fixe (cotisation/adhésion) est actuellement proposé aux membres (voir
    docstring de module) — False si l'Administrateur App l'a explicitement désactivé, OU si la
    ligne n'existe plus du tout.

    Fail-CLOSED (False) si la ligne est absente — changé le 2026-09-17 (retour utilisateur répété :
    "Die Artikel müssen komplett gelöscht werden", après que la version précédente, fail-open,
    faisait réapparaître Cotisation annuelle/Frais d'adhésion à chaque nouvelle connexion dès que
    la ligne était supprimée — au lieu de désactivée — via Django Admin). Un administrateur qui
    supprime la ligne obtient donc maintenant exactement l'effet recherché : le type de paiement
    disparaît, point, sans avoir besoin de repasser par le module de gestion ou un accès shell pour
    le désactiver explicitement. Contrepartie assumée : sur un environnement où la migration 0006
    n'aurait pas encore tourné, cotisation/adhésion seraient elles aussi indisponibles plutôt que de
    retomber sur l'ancien tarif MONTANTS_CATALOGUE — cas couvert par la consigne existante
    d'exécuter `migrate` après chaque déploiement (voir instructions de livraison)."""
    article = ArticleCatalogue.objects.filter(type_fixe=type_article).first()
    return article is not None and article.actif


class Cotisation(models.Model):
    """Écriture de paiement — voir mockup #pg-cotisation (stepper + historique des paiements)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    membre = models.ForeignKey(
        "membres.Membre",
        on_delete=models.PROTECT,
        related_name="cotisations",
    )

    type_article = models.CharField(max_length=20, choices=TypeArticle.choices)
    # Renseigné uniquement quand type_article=autre — voir ArticleCatalogue et
    # CotisationSerializer.validate. on_delete=PROTECT : un article du catalogue référencé par au
    # moins une Cotisation ne peut jamais être supprimé (il est de toute façon seulement
    # désactivable, jamais supprimable, voir ArticleCatalogue.actif).
    article_catalogue = models.ForeignKey(
        ArticleCatalogue,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="cotisations",
    )
    libelle = models.CharField(max_length=200)
    montant = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    # Renseigné uniquement quand type_article=projet (module Projets & Actions, ajouté le
    # 2026-09-22) — voir apps.projets.models.Projet.montant_collecte/nb_contributeurs, qui
    # interrogent ce champ, jamais l'inverse (référence par chaîne "projets.Projet", pas
    # d'import direct, pour ne pas créer de dépendance circulaire entre apps au chargement).
    # on_delete=PROTECT : un projet ayant déjà reçu au moins une contribution ne peut jamais
    # être supprimé (même garantie que article_catalogue ci-dessus).
    projet = models.ForeignKey(
        "projets.Projet",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="contributions",
    )
    mode_paiement = models.CharField(max_length=20, choices=ModePaiement.choices, blank=True)
    statut = models.CharField(
        max_length=20, choices=StatutCotisation.choices, default=StatutCotisation.EN_ATTENTE
    )
    reference_transaction = models.CharField(max_length=64, unique=True, blank=True, null=True)

    # Pertinent uniquement pour type_article=cotisation — utilisé par le pipeline de relance
    # (RICEFW W-001 : "Identifier membres actifs sans cotisation N").
    annee = models.PositiveSmallIntegerField(null=True, blank=True)

    saisie_par = models.ForeignKey(
        "membres.Membre",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="cotisations_saisies",
        help_text=_(
            "Renseigné uniquement si la transaction a été ajoutée manuellement par le "
            "Directeur Financier/Admin pour le compte d'un autre membre (F-015). Vide en "
            "libre-service."
        ),
    )

    date_paiement = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # Betrag und Bezeichnung der zuletzt verschickten Auftragsbestätigung (auftragsmails) : derselbe
    # Stand geht nie zweimal hinaus, eine Änderung löst eine aktualisierte Bestätigung aus.
    auftragsmail_stand = models.CharField(max_length=220, blank=True, default="", editable=False)

    class Meta:
        db_table = "cotisations"
        verbose_name = _("Cotisation")
        verbose_name_plural = _("Cotisations")
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["membre", "type_article", "annee"]),
            models.Index(fields=["statut"]),
        ]

    def __str__(self):
        return f"{self.libelle} — {self.membre} ({self.get_statut_display()})"

    def save(self, *args, **kwargs):
        if self.statut == StatutCotisation.PAYEE:
            # Transaktionsdatum immer setzen, sobald bezahlt (auch bei vorhandener Referenz)
            if not self.date_paiement:
                self.date_paiement = timezone.now()
            if not self.reference_transaction:
                self.reference_transaction = self._generate_reference_transaction()
        super().save(*args, **kwargs)

    def _generate_reference_transaction(self) -> str:
        """
        Format TXN-<année>-<8 hex majuscules>, ex. TXN-2026-A1B2C3D4 (voir génération
        équivalente côté mockup JS, fonction goPayStep). Un suffixe aléatoire (plutôt qu'un
        compteur séquentiel comme Membre.numero_membre) évite tout verrou de concurrence pour
        un identifiant qui n'a pas besoin d'être strictement croissant — la contrainte unique
        sur reference_transaction reste le filet de sécurité en cas de collision (négligeable
        sur 8 caractères hexadécimaux).
        """
        annee = (self.date_paiement or timezone.now()).year
        suffixe = uuid.uuid4().hex[:8].upper()
        return f"TXN-{annee}-{suffixe}"


class CheckpointRelance(models.TextChoices):
    """
    Les 3 échéances du pipeline de relance (RICEFW W-001 "Filtrer J-30/J-7/J+1"), ancrées sur le
    1er janvier de l'année de cotisation N — décision actée avec l'utilisateur (AHM-18) en
    l'absence d'une date d'échéance individuelle par membre dans le FDD/RICEFW d'origine :
      J_MOINS_30 -> 2 décembre N-1
      J_MOINS_7  -> 25 décembre N-1
      J_PLUS_1   -> 2 janvier N (cotisation en retard)
    Voir apps.cotisations.tasks._checkpoint_du_jour pour le calcul.
    """

    J_MOINS_30 = "j_moins_30", _("J-30")
    J_MOINS_7 = "j_moins_7", _("J-7")
    J_PLUS_1 = "j_plus_1", _("J+1")


class RelanceCotisation(models.Model):
    """Journal des relances email envoyées — voir docstring de module ci-dessus et tasks.py."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    membre = models.ForeignKey(
        "membres.Membre",
        on_delete=models.CASCADE,
        related_name="relances_cotisation",
    )
    annee = models.PositiveSmallIntegerField()
    checkpoint = models.CharField(max_length=20, choices=CheckpointRelance.choices)
    envoyee_le = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "relances_cotisation"
        verbose_name = _("Relance cotisation")
        verbose_name_plural = _("Relances cotisation")
        ordering = ["-envoyee_le"]
        constraints = [
            models.UniqueConstraint(
                fields=["membre", "annee", "checkpoint"],
                name="unique_relance_par_membre_annee_checkpoint",
            )
        ]

    def __str__(self):
        return f"{self.get_checkpoint_display()} {self.annee} — {self.membre}"


class AktionsRegel(models.TextChoices):
    FRIST_BALD = "frist_bald", _("Frist läuft bald ab")
    ZIEL_FAST = "ziel_fast", _("Zielbetrag fast erreicht")


class AktionsErinnerung(models.Model):
    """Journal der Erinnerungen an eine Beitragsaktion. Dient zugleich als Sperre gegen
    Doppelversand : je Aktion, Person und Regel höchstens eine Erinnerung, auch wenn die Aufgabe
    erneut läuft."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    artikel = models.ForeignKey(
        ArticleCatalogue, on_delete=models.CASCADE, related_name="erinnerungen_log"
    )
    membre = models.ForeignKey(
        "membres.Membre", on_delete=models.CASCADE, related_name="aktions_erinnerungen"
    )
    regel = models.CharField(max_length=20, choices=AktionsRegel.choices)
    gesendet_am = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "cotisations_aktions_erinnerungen"
        ordering = ["-gesendet_am"]
        constraints = [
            models.UniqueConstraint(
                fields=["artikel", "membre", "regel"], name="unique_aktions_erinnerung"
            )
        ]

    def __str__(self):
        return f"{self.get_regel_display()} — {self.artikel} — {self.membre}"


class ConfigurationRelance(models.Model):
    """
    Date d'échéance de la cotisation annuelle, configurable par année par le Directeur
    Financier/Admin (AHM-54). Remplace l'ancrage fixe au 1er janvier introduit par AHM-18 : les 3
    checkpoints (J-30/J-7/J+1, voir CheckpointRelance) restent calculés relativement à cette date,
    seule la date pivot elle-même est configurable. Une année de cotisation sans ligne ici
    retombe sur le comportement historique (échéance au 1er janvier de cette année) — voir
    apps.cotisations.tasks._checkpoints_du_jour.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    annee = models.PositiveSmallIntegerField(
        unique=True,
        help_text=_("Année de cotisation à laquelle s'applique cette échéance."),
    )
    date_echeance = models.DateField(
        help_text=_("Date à partir de laquelle la cotisation de cette année est en retard.")
    )
    modifie_par = models.ForeignKey(
        "membres.Membre",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        help_text=_("Directeur Financier/Admin ayant défini ou modifié cette échéance en dernier."),
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "configurations_relance"
        verbose_name = _("Configuration de relance")
        verbose_name_plural = _("Configurations de relance")
        ordering = ["-annee"]

    def __str__(self):
        return f"Échéance {self.annee} : {self.date_echeance:%d/%m/%Y}"


class HistoriqueStatutCotisation(models.Model):
    """
    Journal des changements de statut d'une Cotisation (ajouté le 2026-09-19, demande
    utilisateur : "Bei 'Ausstehende Zahlungen' muss es möglich sein die Historie zu behalten und
    Zahlungsstatus nachträglich zu ändern" — décision actée avec l'utilisateur, AskUserQuestion :
    "Admin kann jeden Status ändern + volles Änderungsprotokoll"). Une ligne par transition,
    jamais modifiée ni supprimée (append-only, même principe que Cotisation elle-même) — voir
    CotisationViewSet.changer_statut, seul point d'écriture.

    À ne pas confondre avec `apps.membres.models.HistoriqueStatutMembre` : celui-ci journalise le
    statut ASSOCIATIF du membre PAR ANNÉE (upsert, une ligne par (membre, année)), alors que ce
    modèle-ci journalise CHAQUE changement individuel de `Cotisation.statut` (paiement confirmé,
    correction manuelle, remboursement...), potentiellement plusieurs lignes pour une même
    cotisation au fil du temps.

    Alimenté par les 2 points d'écriture existants du statut d'une Cotisation
    (`CotisationViewSet.marquer_payee`, transition restreinte EN_ATTENTE/ECHOUEE -> PAYEE) et le
    nouveau `CotisationViewSet.changer_statut` (transition libre vers n'importe quel statut,
    réservée au Directeur Financier/Admin, AHM-53 étendu) — jamais créé directement ailleurs.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    cotisation = models.ForeignKey(
        Cotisation, on_delete=models.CASCADE, related_name="historique_statuts"
    )
    ancien_statut = models.CharField(max_length=20, choices=StatutCotisation.choices)
    nouveau_statut = models.CharField(max_length=20, choices=StatutCotisation.choices)
    motif = models.TextField(
        blank=True,
        help_text=_(
            "Raison de la correction, saisie par le Directeur Financier/Admin — vide pour une "
            "transition automatique (ex. marquer_payee sans motif renseigné)."
        ),
    )
    modifie_par = models.ForeignKey(
        "membres.Membre",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        help_text=_("Directeur Financier/Admin à l'origine de ce changement de statut."),
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "cotisations_historique_statuts"
        verbose_name = _("Historique de statut de cotisation")
        verbose_name_plural = _("Historiques de statut de cotisation")
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["cotisation"])]

    def __str__(self):
        return f"{self.cotisation_id} : {self.ancien_statut} → {self.nouveau_statut}"


class StatutZahlungseingang(models.TextChoices):
    OFFEN = "offen", _("Offen (nicht gebucht)")
    GEBUCHT = "gebucht", _("Gebucht")
    VERWORFEN = "verworfen", _("Verworfen")


class Zahlungseingang(models.Model):
    """Per Excel importierter Zahlungseingang (Release 3, 2026-10-12) — Zwischenspeicher VOR dem
    eigentlichen Zahlungsregister `Cotisation`. Ein Eingang ist `offen`, solange Mitglied oder
    Artikel fehlen (oder noch korrigiert wird) ; sobald beides vorliegt, wird er gebucht und es
    entsteht eine bezahlte `Cotisation` (Verknüpfung in `cotisation`). Nichts wird jemals
    gelöscht: `verworfen` blendet einen Eintrag nur aus (Nachvollziehbarkeit, Finanzregister)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    datum = models.DateField()
    betrag = models.DecimalField(
        max_digits=8, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )
    mode_paiement = models.CharField(max_length=20, choices=ModePaiement.choices, blank=True)
    referenz = models.CharField(max_length=64, blank=True)
    verwendungszweck = models.CharField(max_length=255, blank=True)

    membre = models.ForeignKey(
        "membres.Membre",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="zahlungen_import",
    )
    type_article = models.CharField(max_length=20, choices=TypeArticle.choices, blank=True)
    annee = models.PositiveSmallIntegerField(null=True, blank=True)
    libelle = models.CharField(max_length=200, blank=True)

    status = models.CharField(
        max_length=20, choices=StatutZahlungseingang.choices, default=StatutZahlungseingang.OFFEN
    )
    cotisation = models.OneToOneField(
        Cotisation, on_delete=models.SET_NULL, null=True, blank=True, related_name="eingang"
    )
    hinweis = models.CharField(
        max_length=255, blank=True, help_text=_("Grund, warum der Eintrag noch offen ist.")
    )

    quelle_datei = models.CharField(max_length=200, blank=True)
    importiert_von = models.ForeignKey(
        "membres.Membre", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "cotisations_zahlungseingaenge"
        verbose_name = _("Zahlungseingang")
        verbose_name_plural = _("Zahlungseingänge")
        ordering = ["-datum", "-created_at"]
        indexes = [models.Index(fields=["status", "datum"]), models.Index(fields=["referenz"])]

    def __str__(self):
        return f"{self.datum} {self.betrag} € ({self.get_status_display()})"


class ImportListe(models.TextChoices):
    ZAHLUNGSART = "zahlungsart", _("Zahlungsart")
    VERWENDUNGSZWECK = "verwendungszweck", _("Verwendungszweck")


class ImportListenWert(models.Model):
    """Verwaltbarer Auswahlwert für die Dropdown-Spalten der Excel-Vorlage „Zahlungen
    importieren“ (Release 5, 2026-10-12). Liste `zahlungsart` : jeder Wert gehört zu einer festen
    `ModePaiement` (Pflicht) ; Liste `verwendungszweck` : reiner Text. Inaktive Werte erscheinen
    nicht mehr im Dropdown, werden beim Import aber weiter erkannt (alte Dateien)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    liste = models.CharField(max_length=20, choices=ImportListe.choices)
    bezeichnung = models.CharField(max_length=100)
    modus = models.CharField(max_length=20, choices=ModePaiement.choices, blank=True)
    aktiv = models.BooleanField(default=True)
    reihenfolge = models.PositiveSmallIntegerField(default=0)

    class Meta:
        db_table = "cotisations_import_listenwerte"
        verbose_name = _("Listenwert Zahlungsimport")
        verbose_name_plural = _("Listenwerte Zahlungsimport")
        ordering = ["liste", "reihenfolge", "bezeichnung"]
        constraints = [
            models.UniqueConstraint(
                Lower("bezeichnung"),
                "liste",
                name="uniq_import_listenwert_liste_bezeichnung",
            )
        ]

    def __str__(self):
        return f"{self.liste}: {self.bezeichnung}"


# --- Zahlungserinnerungen und -hinweise (Wunsch Ghazi, 2026-12-28) -----------------------------


class ErinnerungsArt(models.TextChoices):
    """Zahlungsarten mit eigener Erinnerungsregel. Der Jahresbeitrag (`cotisation`) fehlt hier
    bewusst : er hat eine Fälligkeit je Jahr (`ConfigurationRelance`), an der auch der
    Mitgliedsstatus hängt."""

    ADHESION = "adhesion", _("Mitgliedschaft")
    EVENEMENT = "evenement", _("Veranstaltung")
    PROJET = "projet", _("Projekt")
    AUTRE = "autre", _("Beitragsartikel")
    AUTRE_LIBRE = "autre_libre", _("Sonstige Zahlung")
    DON = "don", _("Spende")
    BOUTIQUE = "boutique", _("Shop-Bestellung")
    TIPPSPIEL = "tippspiel", _("Tippspiel")


class ErinnerungsRegel(models.Model):
    """Regel je Zahlungsart : fällig X Tage nach dem Auftrag, Erinnerungen X Tage vor und nach der
    Fälligkeit. Alle Regeln sind anfangs aus ; es geht nichts ungewollt hinaus."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    art = models.CharField(max_length=20, choices=ErinnerungsArt.choices, unique=True)
    aktiv = models.BooleanField(default=False)
    faellig_tage = models.PositiveSmallIntegerField(default=14, validators=[MaxValueValidator(365)])
    tage_vor = models.JSONField(default=list, blank=True)
    tage_nach = models.JSONField(default=list, blank=True)
    modifie_par = models.ForeignKey(
        "membres.Membre", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "cotisations_erinnerungsregeln"
        ordering = ["art"]

    def __str__(self):
        return f"{self.get_art_display()} ({'an' if self.aktiv else 'aus'})"


class HinweisQuelle(models.TextChoices):
    COTISATION = "cotisation", _("Zahlung")
    COMMANDE = "commande", _("Shop-Bestellung")
    TIPPSPIEL = "tippspiel", _("Tippspiel")


class MailStatus(models.TextChoices):
    GEPLANT = "geplant", _("Wird versendet")
    GESENDET = "gesendet", _("Gesendet")
    FEHLER = "fehler", _("Fehlgeschlagen")
    AUS = "aus", _("E-Mails sind abgeschaltet")
    KEINE_ADRESSE = "keine_adresse", _("Keine E-Mail-Adresse")


class Zahlungshinweis(models.Model):
    """Protokoll aller Zahlungshinweise, automatisch (`tage_offset` gesetzt : -3 = 3 Tage vor,
    7 = 7 Tage nach Fälligkeit) oder von Hand gesendet. Sperrt zugleich den Doppelversand."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    quelle = models.CharField(max_length=20, choices=HinweisQuelle.choices)
    objekt_id = models.UUIDField()
    membre = models.ForeignKey(
        "membres.Membre", on_delete=models.CASCADE, related_name="zahlungshinweise"
    )
    automatisch = models.BooleanField(default=False)
    tage_offset = models.SmallIntegerField(null=True, blank=True)
    faellig_am = models.DateField(null=True, blank=True)
    nachricht = models.TextField(blank=True)
    in_app = models.BooleanField(default=False)
    mail_status = models.CharField(
        max_length=20, choices=MailStatus.choices, default=MailStatus.GEPLANT
    )
    gesendet_von = models.ForeignKey(
        "membres.Membre", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    gesendet_am = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "cotisations_zahlungshinweise"
        ordering = ["-gesendet_am"]
        indexes = [models.Index(fields=["quelle", "objekt_id"])]
        constraints = [
            models.UniqueConstraint(
                fields=["quelle", "objekt_id", "tage_offset"],
                condition=models.Q(automatisch=True),
                name="uniq_zahlungshinweis_automatisch",
            )
        ]

    def __str__(self):
        return f"{self.get_quelle_display()} {self.objekt_id} — {self.membre}"


def zahlungs_qr_pfad(instance, filename):
    # Privater Bucket (signierte Adressen) ; den Dateinamen vergibt der Validator neu.
    return f"zahlungs-qr/{filename}"


class Zahlungsverbindung(models.Model):
    """Bank- und PayPal-Daten des Vereins, in der App änderbar (nur App-Administrator). Eine Zeile
    (pk=1). Das PayPal-Secret liegt verschlüsselt (SECRET_FIELD_KEY) und verlässt den Server nie
    wieder ; die API sagt nur, ob eines hinterlegt ist."""

    class PayPalModus(models.TextChoices):
        SANDBOX = "sandbox", _("Test (Sandbox)")
        LIVE = "live", _("Live")

    id = models.AutoField(primary_key=True)
    kontoinhaber = models.CharField(max_length=140, default="Clubistes in Deutschland e.V.")
    iban = models.CharField(max_length=34, blank=True, default="DE38100900002891490006")
    bic = models.CharField(max_length=11, blank=True)
    bank = models.CharField(max_length=140, blank=True)

    paypal_email = models.EmailField(blank=True, default="info@clubistesindeutschland.org")
    paypal_hinweis_de = models.CharField(
        max_length=300,
        blank=True,
        default="Bitte als „Freunde und Familie“ senden, damit keine Gebühren anfallen.",
    )
    paypal_hinweis_fr = models.CharField(
        max_length=300,
        blank=True,
        default="Merci d'envoyer en tant qu'« Amis et Famille » afin d'éviter des frais.",
    )

    # QR-Bilder zum Scannen beim Bezahlen (Wunsch Ghazi, 2026-12-28). Ändert sich die IBAN bzw. die
    # PayPal-Adresse, wird das zugehörige Bild entfernt : es würde sonst aufs alte Konto zeigen.
    qr_bank = models.ImageField(
        upload_to=zahlungs_qr_pfad, storage=JustificatifsStorage(), null=True, blank=True
    )
    qr_paypal = models.ImageField(
        upload_to=zahlungs_qr_pfad, storage=JustificatifsStorage(), null=True, blank=True
    )

    paypal_modus = models.CharField(
        max_length=10, choices=PayPalModus.choices, default=PayPalModus.SANDBOX
    )
    paypal_client_id = models.CharField(max_length=200, blank=True)
    paypal_client_secret = EncryptedCharField(max_length=300, blank=True, default="")
    paypal_webhook_id = models.CharField(max_length=200, blank=True)

    modifie_par = models.ForeignKey(
        "accounts.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "cotisations_zahlungsverbindung"
        verbose_name = _("Zahlungsverbindung")
        verbose_name_plural = _("Zahlungsverbindung")

    def __str__(self):
        return "Zahlungsverbindung"

    @classmethod
    def get_solo(cls) -> "Zahlungsverbindung":
        return cls.objects.get_or_create(pk=1)[0]


class Teilzahlung(models.Model):
    """Ein eingegangener Teil einer noch offenen Zahlung (Ghazi, 30.12.2026). Die Zahlung bleibt
    offen, bis die Teile den Betrag erreichen ; erst dann laufen die Folgen der Bestätigung.
    `quelle`/`objekt_id` wie bei Zahlungshinweis : Cotisation oder Shop-Bestellung."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    quelle = models.CharField(max_length=20, choices=HinweisQuelle.choices)
    objekt_id = models.UUIDField()
    betrag = models.DecimalField(
        max_digits=8, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )
    datum = models.DateField()
    mode_paiement = models.CharField(max_length=20, blank=True)
    notiz = models.CharField(max_length=200, blank=True)
    erfasst_von = models.ForeignKey(
        "accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    # Zurückgenommen über eine genehmigte Zahlungskorrektur ; nie gelöscht.
    storniert_am = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "cotisations_teilzahlungen"
        ordering = ["datum", "created_at"]
        indexes = [models.Index(fields=["quelle", "objekt_id"])]

    def __str__(self):
        return f"{self.betrag} € — {self.quelle} {self.objekt_id}"


class KorrekturAktion(models.TextChoices):
    ZURUECKSETZEN = "zuruecksetzen", _("Zahlung ist nicht (vollständig) eingegangen")
    ERSTATTET = "erstattet", _("Betrag wurde erstattet")
    STORNIERT = "storniert", _("Zahlung stornieren")
    ANGABEN = "angaben", _("Betrag, Datum oder Zahlungsart berichtigen")
    TEILZAHLUNG = "teilzahlung", _("Teilzahlung zurücknehmen")


class KorrekturStatus(models.TextChoices):
    OFFEN = "offen", _("Wartet auf Genehmigung")
    GENEHMIGT = "genehmigt", _("Genehmigt und ausgeführt")
    ABGELEHNT = "abgelehnt", _("Abgelehnt")
    ZURUECKGEZOGEN = "zurueckgezogen", _("Zurückgezogen")


class Zahlungsbestaetigung(models.Model):
    """Wer eine Zahlung wann von Hand bestätigt hat : diese Person darf sie 24 Stunden lang ohne
    zweite Person zurücksetzen (korrekturen.py). Eine Zeile je Zahlung, die neueste zählt."""

    quelle = models.CharField(max_length=20, choices=HinweisQuelle.choices)
    objekt_id = models.UUIDField()
    von = models.ForeignKey("accounts.User", on_delete=models.CASCADE, related_name="+")
    am = models.DateTimeField()

    class Meta:
        db_table = "cotisations_bestaetigungen"
        constraints = [
            models.UniqueConstraint(
                fields=["quelle", "objekt_id"], name="eine_bestaetigung_je_zahlung"
            )
        ]

    def __str__(self):
        return f"{self.quelle} {self.objekt_id}"


class Zahlungskorrektur(models.Model):
    """Korrektur einer schon bestätigten Zahlung nach dem Vier-Augen-Prinzip : eine Person
    beantragt mit Begründung, eine andere genehmigt. Ausgeführt wird erst bei der Genehmigung
    (siehe korrekturen.py)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    quelle = models.CharField(max_length=20, choices=HinweisQuelle.choices)
    objekt_id = models.UUIDField()
    membre = models.ForeignKey(
        "membres.Membre", on_delete=models.CASCADE, related_name="zahlungskorrekturen"
    )
    bezeichnung = models.CharField(max_length=220)
    aktion = models.CharField(max_length=20, choices=KorrekturAktion.choices)
    begruendung = models.CharField(max_length=1000)
    # Beim Zurücksetzen : was wirklich eingegangen ist (0 = nichts).
    erhalten = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    neu_betrag = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    neu_datum = models.DateField(null=True, blank=True)
    neu_mode = models.CharField(max_length=20, blank=True)
    teilzahlung = models.ForeignKey(
        Teilzahlung, null=True, blank=True, on_delete=models.CASCADE, related_name="+"
    )
    # Stand der Zahlung beim Antrag ; hat er sich geändert, wird nicht mehr ausgeführt.
    vorher = models.JSONField(default=dict)
    folgen = models.JSONField(default=list, blank=True)

    status = models.CharField(
        max_length=20, choices=KorrekturStatus.choices, default=KorrekturStatus.OFFEN
    )
    beantragt_von = models.ForeignKey(
        "accounts.User", null=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    entschieden_von = models.ForeignKey(
        "accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    entschieden_am = models.DateTimeField(null=True, blank=True)
    entscheidung_grund = models.CharField(max_length=500, blank=True)
    # Eigene, versehentliche Bestätigung innerhalb von 24 Stunden : ohne zweite Person.
    sofort = models.BooleanField(default=False)

    class Meta:
        db_table = "cotisations_korrekturen"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["quelle", "objekt_id"],
                condition=models.Q(status="offen"),
                name="eine_offene_korrektur_je_zahlung",
            )
        ]

    def __str__(self):
        return f"{self.get_aktion_display()} — {self.bezeichnung}"

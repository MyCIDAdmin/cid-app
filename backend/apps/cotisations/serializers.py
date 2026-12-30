"""
Serializers — app cotisations.

Le montant et le libellé des types d'article au tarif fixe de l'association (cotisation
annuelle, frais d'adhésion) sont recalculés côté serveur — jamais fait confiance au frontend
(CLAUDE.md §8). `membre` et `saisie_par` sont résolus par la vue (voir views.perform_create),
pas par le client : un membre normal ne peut créer une cotisation que pour lui-même.
"""

from django.utils import timezone
from rest_framework import serializers

from .models import (
    ArticleCatalogue,
    ConfigurationRelance,
    Cotisation,
    HistoriqueStatutCotisation,
    ModePaiement,
    StatutCotisation,
    TypeArticle,
    article_catalogue_fixe_actif,
    montant_catalogue,
)
from .teilfelder import TeilzahlungsFelder


def _valider_date_paiement_non_future(value):
    """Partagé par `MarquerPayeeSerializer`/`ChangerStatutCotisationSerializer` ci-dessous —
    ajouté le 2026-09-29 (demande utilisateur : "Bei Zahlungsbestätigung [...] das
    Transaktionsdatum bei der Bestätigung hinzufügen") : une date de transaction future n'a pas
    de sens (le paiement ne peut pas avoir eu lieu avant d'être confirmé)."""
    if value and value > timezone.localdate():
        raise serializers.ValidationError("La date de transaction ne peut pas être dans le futur.")
    return value


class ArticleCatalogueSerializer(serializers.ModelSerializer):
    # Fortschritt einer Beitragsaktion : nur BEZAHLTE Beiträge zählen (offene Überweisungen nicht).
    gesammelt = serializers.SerializerMethodField()
    beitragende = serializers.SerializerMethodField()
    fortschritt = serializers.SerializerMethodField()
    abgelaufen = serializers.BooleanField(read_only=True)

    class Meta:
        model = ArticleCatalogue
        fields = [
            "id",
            "libelle",
            "montant",
            "actif",
            "type_fixe",
            "beschreibung",
            "dringend",
            "frist",
            "zielbetrag",
            "oeffentlich",
            "erinnerungen",
            "betrag_erhoehbar",
            "gesammelt",
            "beitragende",
            "fortschritt",
            "abgelaufen",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "type_fixe", "created_at", "updated_at"]
        extra_kwargs = {
            # `default=True` explicite : sans lui, DRF.BooleanField.get_value() traite un payload
            # multipart/form-data comme un formulaire HTML et renvoie False (pas le défaut modèle)
            # quand le champ est absent — un client qui ne transmet pas `actif` à la création (cas
            # normal : NouvelArticleForm côté frontend n'envoie que libelle/montant) doit tout de
            # même obtenir un article actif par défaut, quel que soit l'encodage de la requête.
            "actif": {"default": True},
        }

    def get_gesammelt(self, obj) -> str:
        summe, _anzahl = obj.fortschritt()
        return f"{summe:.2f}"

    def get_beitragende(self, obj) -> int:
        _summe, anzahl = obj.fortschritt()
        return anzahl

    def get_fortschritt(self, obj) -> int | None:
        """Prozent des Zielbetrags (0 bis 100, gedeckelt) oder None ohne Zielbetrag."""
        if not obj.zielbetrag:
            return None
        summe, _anzahl = obj.fortschritt()
        return int(min(100, (summe / obj.zielbetrag) * 100))

    def validate_beschreibung(self, value):
        from apps.regionen import formattext

        return formattext.bereinige(value or "")

    def validate_frist(self, value):
        # Nur eine NEU gesetzte oder geänderte Frist darf nicht in der Vergangenheit liegen ;
        # ein unverändertes altes Datum bleibt beim Speichern anderer Felder gültig.
        if value and value < timezone.localdate():
            if self.instance is None or self.instance.frist != value:
                raise serializers.ValidationError(
                    "Die Frist darf nicht in der Vergangenheit liegen."
                )
        return value

    def update(self, instance, validated_data):
        # Ajouté le 2026-09-17 : pour les 2 lignes techniques `type_fixe` (cotisation/adhésion,
        # voir docstring de module ArticleCatalogue), le libellé affiché aux membres reste piloté
        # par les clés i18n existantes, jamais par ce champ — on ignore silencieusement toute
        # tentative de le modifier plutôt que de lever une erreur (seuls montant/actif comptent
        # pour ces 2 lignes ; le frontend n'affiche d'ailleurs pas de champ libellé éditable pour
        # elles, voir ArticlesCatalogueCotisationPage).
        if instance.type_fixe:
            validated_data.pop("libelle", None)
            # Beitragsaktions-Felder gibt es nur für eigene Artikel, nie für Mitgliedsbeitrag
            # und Aufnahmegebühr.
            for feld in AKTIONS_FELDER:
                validated_data.pop(feld, None)
        return super().update(instance, validated_data)

    def validate(self, attrs):
        erinnerungen = attrs.get("erinnerungen", getattr(self.instance, "erinnerungen", False))
        frist = attrs.get("frist", getattr(self.instance, "frist", None))
        ziel = attrs.get("zielbetrag", getattr(self.instance, "zielbetrag", None))
        if erinnerungen and not frist and not ziel:
            raise serializers.ValidationError(
                {
                    "erinnerungen": (
                        "Für Erinnerungen braucht die Aktion eine Frist oder einen Zielbetrag."
                    )
                }
            )
        return attrs


AKTIONS_FELDER = (
    "beschreibung",
    "dringend",
    "frist",
    "zielbetrag",
    "oeffentlich",
    "erinnerungen",
    "betrag_erhoehbar",
)


class CotisationSerializer(TeilzahlungsFelder, serializers.ModelSerializer):
    teil_quelle = "cotisation"

    class Meta:
        model = Cotisation
        fields = [
            "id",
            "membre",
            "type_article",
            "article_catalogue",
            "projet",
            "libelle",
            "montant",
            "mode_paiement",
            "statut",
            "reference_transaction",
            "annee",
            "saisie_par",
            "date_paiement",
            "teil_bezahlt",
            "korrektur_offen",
            "sofort_ruecksetzbar",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "reference_transaction",
            "saisie_par",
            "date_paiement",
            "created_at",
            "updated_at",
        ]
        extra_kwargs = {
            "membre": {"required": False},
            # Non requis en entrée pour cotisation/adhésion/autre : imposés côté serveur
            # ci-dessous (tarif catalogue). Requis manuellement pour les autres types dans
            # validate().
            "libelle": {"required": False},
            "montant": {"required": False},
            "article_catalogue": {"required": False},
            "projet": {"required": False},
        }

    def validate(self, attrs):
        type_article = attrs.get("type_article", getattr(self.instance, "type_article", None))
        erreurs = {}

        if type_article == TypeArticle.COTISATION:
            # Depuis le 2026-09-17, le tarif n'est plus un dict figé : il est lu dans
            # ArticleCatalogue (voir docstring de module) et peut être désactivé par
            # l'Administrateur App, tout comme un article personnalisé.
            if not article_catalogue_fixe_actif(TypeArticle.COTISATION):
                erreurs["type_article"] = "Ce type d'article n'est plus disponible."
            else:
                attrs.setdefault("annee", timezone.now().year)
                attrs["libelle"] = f"Cotisation annuelle {attrs['annee']}"
                attrs["montant"] = montant_catalogue(TypeArticle.COTISATION)
        elif type_article == TypeArticle.ADHESION:
            if not article_catalogue_fixe_actif(TypeArticle.ADHESION):
                erreurs["type_article"] = "Ce type d'article n'est plus disponible."
            else:
                attrs["libelle"] = "Frais d'adhésion"
                attrs["montant"] = montant_catalogue(TypeArticle.ADHESION)
        elif type_article == TypeArticle.AUTRE:
            # Ajouté le 2026-09-17 — même principe que ci-dessus (CLAUDE.md §8) : le montant/
            # libellé d'un article du catalogue est toujours recalculé côté serveur à partir de
            # l'article référencé, jamais fait confiance au client, voir ArticleCatalogue.
            article = attrs.get("article_catalogue")
            if article is None:
                erreurs["article_catalogue"] = "Ce champ est requis pour ce type d'article."
            elif not article.actif:
                erreurs["article_catalogue"] = "Cet article n'est plus disponible."
            elif article.abgelaufen:
                # Beitragsaktion : nach dem Fristende (letzter Tag inklusive) keine neue Zahlung.
                erreurs["article_catalogue"] = "Die Frist dieser Aktion ist abgelaufen."
            else:
                attrs["libelle"] = article.libelle
                gewuenscht = attrs.get("montant")
                if article.betrag_erhoehbar and gewuenscht is not None:
                    # Mindestbetrag : das Mitglied darf erhöhen, nie unterschreiten.
                    if gewuenscht < article.montant:
                        erreurs["montant"] = (
                            f"Der Betrag muss mindestens {article.montant:.2f} € betragen."
                        )
                else:
                    attrs["montant"] = article.montant
        elif type_article == TypeArticle.PROJET:
            # Ajouté le 2026-09-22 (module Projets & Actions, demande utilisateur point 2) —
            # montant/libellé libres comme DON, mais avec 3 règles serveur supplémentaires
            # propres au projet référencé (CLAUDE.md §8 : jamais fait confiance au client).
            projet = attrs.get("projet")
            if projet is None:
                erreurs["projet"] = "Ce champ est requis pour ce type d'article."
            else:
                if projet.sichtbarkeit != "veroeffentlicht":
                    # Un brouillon n'est visible que de l'équipe : jamais de contribution libre
                    # tant que le projet n'est pas publié (2026-10-06).
                    erreurs["projet"] = "Ce projet n'est pas encore publié."
                elif not projet.cagnote_active:
                    erreurs["projet"] = (
                        "Les contributions libres ne sont pas activées pour ce projet."
                    )
                elif projet.echeance_depassee:
                    erreurs["projet"] = "La date limite de ce projet est dépassée."
                if not attrs.get("libelle", "").strip():
                    attrs["libelle"] = f"Contribution — {projet.titre}"
                if attrs.get("montant") is None:
                    erreurs["montant"] = "Ce champ est requis pour ce type d'article."
        else:
            if not attrs.get("libelle", "").strip():
                erreurs["libelle"] = "Ce champ est requis pour ce type d'article."
            if attrs.get("montant") is None:
                erreurs["montant"] = "Ce champ est requis pour ce type d'article."

        if erreurs:
            raise serializers.ValidationError(erreurs)

        return attrs


class ConfigurationRelanceSerializer(serializers.ModelSerializer):
    """AHM-54 — `modifie_par` est résolu par la vue (l'utilisateur courant), pas par le client."""

    class Meta:
        model = ConfigurationRelance
        fields = ["id", "annee", "date_echeance", "modifie_par", "created_at", "updated_at"]
        read_only_fields = ["id", "modifie_par", "created_at", "updated_at"]


class HistoriqueStatutCotisationSerializer(serializers.ModelSerializer):
    """Entièrement en lecture seule côté API — une entrée n'est jamais créée/modifiée par un
    appel client, seulement par CotisationViewSet.marquer_payee/changer_statut (voir docstring de
    module de models.HistoriqueStatutCotisation)."""

    modifie_par_nom = serializers.SerializerMethodField()

    class Meta:
        model = HistoriqueStatutCotisation
        fields = [
            "id",
            "cotisation",
            "ancien_statut",
            "nouveau_statut",
            "motif",
            "modifie_par",
            "modifie_par_nom",
            "created_at",
        ]
        read_only_fields = fields

    def get_modifie_par_nom(self, obj) -> str | None:
        if obj.modifie_par is None:
            return None
        return f"{obj.modifie_par.prenom} {obj.modifie_par.nom}"


class ChangerStatutCotisationSerializer(serializers.Serializer):
    """Payload de `CotisationViewSet.changer_statut` (AHM-53 étendu, 2026-09-19) — jamais
    persisté directement : la vue s'en sert uniquement pour valider l'entrée avant d'appliquer le
    changement elle-même (voir views.py)."""

    statut = serializers.ChoiceField(choices=StatutCotisation.choices)
    motif = serializers.CharField(required=False, allow_blank=True, default="")
    # Ajouté le 2026-09-29 (demande utilisateur : "Transaktionsdatum bei der Bestätigung
    # hinzufügen") — pertinent uniquement quand statut=payee (voir views.changer_statut) ;
    # silencieusement ignoré pour toute autre transition.
    date_paiement = serializers.DateField(required=False, allow_null=True, default=None)

    def validate_date_paiement(self, value):
        return _valider_date_paiement_non_future(value)


class MarquerPayeeSerializer(serializers.Serializer):
    """Payload de `CotisationViewSet.marquer_payee` — jamais persisté directement (voir
    views.py). Ajouté le 2026-09-29 (demande utilisateur : "Bei Zahlungsbestätigung Im Modul
    'Zahlungen' [...] das Transaktionsdatum bei der Bestätigung hinzufügen") : `date_paiement`
    optionnel — quand absent, comportement inchangé (`Cotisation.save()` date automatiquement à
    `timezone.now()`, voir models.py). `mode_paiement` reste optionnel ici (la vue exige
    qu'il soit déjà renseigné OU fourni ici, voir views.py — cette exigence conditionnelle ne se
    prête pas à `required=True`)."""

    mode_paiement = serializers.ChoiceField(
        choices=ModePaiement.choices, required=False, allow_blank=True, default=""
    )
    date_paiement = serializers.DateField(required=False, allow_null=True, default=None)

    def validate_date_paiement(self, value):
        return _valider_date_paiement_non_future(value)

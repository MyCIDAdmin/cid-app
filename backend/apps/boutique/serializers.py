"""
Serializers — app boutique.

Le prix final n'est jamais fait confiance au frontend (CLAUDE.md §8) : PasserCommandeSerializer
ne reçoit que des couples (variante, quantité) ; le prix unitaire (gelé sur la ligne) et le
montant total sont entièrement recalculés côté serveur dans CommandeViewSet.passer (voir
views.py), sous verrou transactionnel pour un stock toujours cohérent.
"""

from django.utils import timezone
from rest_framework import serializers

from apps.communaute.validators import valider_et_reencoder_photo
from apps.cotisations.teilfelder import TeilzahlungsFelder
from apps.membres.models import Membre
from apps.uebersetzung.serializers import UebersetzungenField

from . import panier, reservierungen
from .models import (
    STATUTS_RETOURNABLES,
    BonAchat,
    Commande,
    LigneCommande,
    ModePaiementCommande,
    MotifRetour,
    Produit,
    ProduitImage,
    RegleReduction,
    Reservierung,
    ReservierungsModus,
    Retour,
    StatutCommande,
    StatutProduit,
    TypeProduit,
    TypeReduction,
    VarianteProduit,
    bon_achat_montant_max,
    bon_achat_montant_min,
)


class VarianteProduitSerializer(serializers.ModelSerializer):
    """Variante mit Bestand und optionalem eigenem Preis (Release 6, 2026-10-12). `prix` und
    `prix_membre` sind die Rohwerte (Verwaltung) ; `prix_affiche`/`est_prix_membre` der für den
    aktuellen Benutzer gültige Preis — immer über Produit.prix_pour_membre (CLAUDE.md §8)."""

    prix_final = serializers.SerializerMethodField()
    prix_affiche = serializers.SerializerMethodField()
    est_prix_membre = serializers.SerializerMethodField()
    stock_verfuegbar = serializers.SerializerMethodField()

    class Meta:
        model = VarianteProduit
        fields = [
            "id",
            "produit",
            "taille",
            "couleur",
            "stock",
            "stock_verfuegbar",
            "prix",
            "prix_membre",
            "prix_final",
            "prix_affiche",
            "est_prix_membre",
        ]
        read_only_fields = ["id"]

    def _membre_courant(self):
        request = self.context.get("request")
        user = getattr(request, "user", None)
        return getattr(user, "membre", None) if user is not None else None

    def get_stock_verfuegbar(self, variante):
        """Lagerstand abzüglich der Warenkörbe ANDERER (Warenkorb-Reservierung, 2026-10-20) —
        die Fremdmengen werden pro Request nur einmal geladen (Kontext-Cache)."""
        if variante.produit.type_produit == TypeProduit.BON_ACHAT:
            return variante.stock
        karte = self.context.get("_panier_fremdmengen")
        if karte is None:
            karte = panier.bestandskarte(self._membre_courant())
            self.context["_panier_fremdmengen"] = karte
        return max(variante.stock - karte.get(variante.id, 0), 0)

    def get_prix_final(self, variante):
        return str(variante.produit.prix_final_pour(variante))

    def get_prix_affiche(self, variante):
        prix, _ist = variante.produit.prix_pour_membre(self._membre_courant(), variante)
        return str(prix)

    def get_est_prix_membre(self, variante):
        _prix, ist = variante.produit.prix_pour_membre(self._membre_courant(), variante)
        return ist


class ProduitImageSerializer(serializers.ModelSerializer):
    """Photo supplémentaire de la galerie produit (demande utilisateur du 2026-09-27, point
    13.1) — même principe que apps.projets.serializers.ProjetImageSerializer : validation
    MIME/ré-encodage systématiques (CLAUDE.md §8), `produit` immuable après création pour
    éviter toute réassignation IDOR (voir update ci-dessous)."""

    class Meta:
        model = ProduitImage
        fields = ["id", "produit", "image", "ordre", "uploaded_by", "created_at"]
        read_only_fields = ["id", "uploaded_by", "created_at"]
        extra_kwargs = {"produit": {"required": True}}

    def validate_image(self, image):
        return valider_et_reencoder_photo(image)

    def update(self, instance, validated_data):
        # Même verrou que ProjetImageSerializer.update (CID-SCD-001 §2.3 A01) : `produit` ne
        # doit jamais être réassignable depuis une modification de l'image elle-même.
        validated_data.pop("produit", None)
        return super().update(instance, validated_data)


class RegleReductionSerializer(serializers.ModelSerializer):
    """CRUD des paliers de réduction par quantité (demande utilisateur du 2026-09-23) —
    Bureau Admin+ en écriture, voir CatalogueBoutiquePermission (même classe que Produit/
    VarianteProduit, réutilisée telle quelle pour RegleReductionViewSet)."""

    class Meta:
        model = RegleReduction
        fields = [
            "id",
            "produit",
            "seuil_quantite",
            "type_reduction",
            "pourcentage",
            "actif",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate(self, attrs):
        # merge avec l'instance existante pour un update partiel (PATCH ne renvoie pas
        # forcément type_reduction si seul `actif` change, par ex.).
        type_reduction = attrs.get("type_reduction", getattr(self.instance, "type_reduction", None))
        pourcentage = attrs.get("pourcentage", getattr(self.instance, "pourcentage", None))
        if type_reduction == TypeReduction.POURCENTAGE and not pourcentage:
            raise serializers.ValidationError(
                {"pourcentage": "Requis pour une règle de type pourcentage."}
            )
        if type_reduction == TypeReduction.ARTICLE_OFFERT and pourcentage:
            raise serializers.ValidationError(
                {"pourcentage": "Sans effet pour une règle « article offert » — laisser vide."}
            )
        return attrs


class ProduitSerializer(serializers.ModelSerializer):
    variantes = VarianteProduitSerializer(many=True, read_only=True)
    # Galerie de photos supplémentaires (demande utilisateur du 2026-09-27, point 13.1) — même
    # principe que ProjetSerializer.images : `image` reste l'image principale/kachel du
    # catalogue, ces photos-ci sont les visuels additionnels visibles sur la fiche produit.
    images = ProduitImageSerializer(many=True, read_only=True)
    stock_total = serializers.IntegerField(read_only=True)
    stock_faible = serializers.BooleanField(read_only=True)
    en_rupture = serializers.BooleanField(read_only=True)
    prix_final = serializers.DecimalField(max_digits=8, decimal_places=2, read_only=True)
    # Uniquement les règles actives (demande utilisateur du 2026-09-23) — l'admin gère
    # l'ensemble (actives et inactives) via /boutique/regles-reduction/?produit=<id>, ce champ
    # nested sert seulement l'affichage catalogue/panier (CataloguePage, PanierCommandePage).
    regles_reduction_actives = serializers.SerializerMethodField()
    # Écriture uniquement — pratique pour saisir le stock disponible dès la création du
    # produit (mockup #m-newprod) sans passer par le panneau "gérer les variantes" : crée
    # automatiquement une VarianteProduit "unique" (taille/couleur vides, voir docstring
    # module) portant ce stock. Ignoré en modification (`update`) pour ne pas perturber la
    # gestion fine des variantes existantes.
    stock_initial = serializers.IntegerField(write_only=True, required=False, min_value=0)
    # Prix membre/non-membre (demande utilisateur, mycid.org/shop) — `prix_affiche`/
    # `est_prix_membre` sont calculés ici à partir de request.user (context, injecté
    # automatiquement par ProduitViewSet/GenericAPIView.get_serializer_context) plutôt que dans
    # Produit.prix_pour_membre seul : c'est la SEULE information que le frontend doit utiliser
    # pour afficher un prix (jamais recalculer lui-même à partir de `prix_membre` brut + un
    # statut membre qu'il connaîtrait par ailleurs — CLAUDE.md §8, même principe que prix_final).
    # Le montant réellement facturé à la commande est résolu séparément, avec le même
    # Produit.prix_pour_membre, par CommandeViewSet._construire_ligne_avec_reduction — jamais à
    # partir de ces deux champs en lecture seule.
    prix_affiche = serializers.SerializerMethodField()
    est_prix_membre = serializers.SerializerMethodField()
    # Reservierung (Release 4): Restmenge (None = unbegrenzt), ob noch offen (Frist + Limit) und
    # was das angemeldete Mitglied schon reserviert/bestellt hat — nur zur Anzeige, die
    # verbindliche Prüfung passiert serverseitig in apps.boutique.reservierungen.
    prix_ab = serializers.SerializerMethodField()
    preise_unterschiedlich = serializers.SerializerMethodField()
    # „Exklusiv für Mitglieder“ : `nur_mitglieder` (schreibbar) + `zugang_gesperrt` (nur Anzeige:
    # True, wenn der aktuelle Nutzer kein aktives Mitglied ist) — verbindlich prüft der Server.
    zugang_gesperrt = serializers.SerializerMethodField()
    reservierung_verfuegbar = serializers.SerializerMethodField()
    reservierung_offen = serializers.SerializerMethodField()
    reservierung_meine_menge = serializers.SerializerMethodField()

    uebersetzungen = UebersetzungenField()

    class Meta:
        model = Produit
        fields = [
            "id",
            "uebersetzungen",
            "nom",
            "categorie",
            "type_produit",
            "description",
            "prix",
            "pourcentage_reduction",
            "prix_final",
            "prix_membre",
            "prix_affiche",
            "est_prix_membre",
            "prix_ab",
            "preise_unterschiedlich",
            "image",
            "images",
            "statut",
            "nouveaute",
            "nur_mitglieder",
            "zugang_gesperrt",
            "seuil_alerte_stock",
            "stock_initial",
            "variantes",
            "stock_total",
            "stock_faible",
            "en_rupture",
            "regles_reduction_actives",
            "reservierung_modus",
            "reservierung_frist",
            "reservierung_max_gesamt",
            "reservierung_max_pro_mitglied",
            "reservierung_zahlungsfrist_tage",
            "reservierung_verfuegbar",
            "reservierung_offen",
            "reservierung_meine_menge",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]
        extra_kwargs = {
            "reservierung_max_gesamt": {"min_value": 1},
            "reservierung_max_pro_mitglied": {"min_value": 1},
        }

    def _membre_courant(self):
        """Le membre du user de la requête en cours, ou None (visiteur non lié à une fiche
        Membre) — voir Produit.prix_pour_membre. `context["request"]` est absent dans certains
        contextes de sérialisation hors requête (ex. tests directs du serializer) : traité
        alors comme un visiteur anonyme (prix_final), jamais une erreur."""
        request = self.context.get("request")
        user = getattr(request, "user", None)
        return getattr(user, "membre", None) if user is not None else None

    def get_prix_affiche(self, produit):
        prix, _est_prix_membre = produit.prix_pour_membre(self._membre_courant())
        return str(prix)

    def get_est_prix_membre(self, produit):
        _prix, est_prix_membre = produit.prix_pour_membre(self._membre_courant())
        return est_prix_membre

    def get_zugang_gesperrt(self, produit):
        return not produit.ist_zugaenglich_fuer(self._membre_courant())

    def _variantenpreise(self, produit):
        membre = self._membre_courant()
        return [
            produit.prix_pour_membre(membre, v)[0]
            for v in produit.variantes.all()
            if v.produit_id == produit.id
        ] or [produit.prix_pour_membre(membre)[0]]

    def get_prix_ab(self, produit):
        """Günstigster Preis über alle Varianten (für „ab X €“ im Katalog)."""
        return str(min(self._variantenpreise(produit)))

    def get_preise_unterschiedlich(self, produit):
        return len(set(self._variantenpreise(produit))) > 1

    def validate(self, attrs):
        modus = attrs.get(
            "reservierung_modus",
            getattr(self.instance, "reservierung_modus", ReservierungsModus.AUS),
        )
        typ = attrs.get(
            "type_produit", getattr(self.instance, "type_produit", TypeProduit.PHYSIQUE)
        )
        if modus != ReservierungsModus.AUS and typ == TypeProduit.BON_ACHAT:
            raise serializers.ValidationError(
                {"reservierung_modus": "Gutscheine können nicht reserviert werden."}
            )
        return attrs

    def get_reservierung_verfuegbar(self, produit):
        return reservierungen.verfuegbare_menge(produit)

    def get_reservierung_offen(self, produit):
        return reservierungen.ist_offen(produit)

    def get_reservierung_meine_menge(self, produit):
        membre = self._membre_courant()
        if membre is None or produit.reservierung_modus == ReservierungsModus.AUS:
            return 0
        return reservierungen.reservierte_menge(produit, membre)

    def get_regles_reduction_actives(self, produit):
        regles = [r for r in produit.regles_reduction.all() if r.actif]
        regles.sort(key=lambda r: r.seuil_quantite)
        return RegleReductionSerializer(regles, many=True).data

    def create(self, validated_data):
        stock_initial = validated_data.pop("stock_initial", None)
        produit = super().create(validated_data)
        # Un "bon_achat" a déjà sa VarianteProduit "sentinelle" unique auto-créée par
        # Produit.save() (voir TypeProduit.BON_ACHAT) — stock_initial n'a aucun sens pour ce
        # type (pas de stock réel) et DOIT être ignoré ici, sinon la création d'une seconde
        # VarianteProduit(taille="", couleur="") viole la contrainte d'unicité
        # "une_seule_variante_par_combinaison" (bug réel constaté en production le 2026-09-23 :
        # GestionCatalogueTab envoie toujours stock_initial=0 par défaut, même masqué côté UI
        # pour ce type — voir aussi le nettoyage côté payload dans handleChangerType/handleCreer).
        if stock_initial is not None and produit.type_produit != TypeProduit.BON_ACHAT:
            VarianteProduit.objects.create(
                produit=produit, taille="", couleur="", stock=stock_initial
            )
        return produit

    def update(self, instance, validated_data):
        # stock_initial n'a de sens qu'à la création — voir commentaire du champ ci-dessus.
        validated_data.pop("stock_initial", None)
        return super().update(instance, validated_data)


class LigneCommandeSerializer(serializers.ModelSerializer):
    sous_total = serializers.DecimalField(max_digits=8, decimal_places=2, read_only=True)
    sous_total_net = serializers.DecimalField(max_digits=8, decimal_places=2, read_only=True)
    quantite_retournee = serializers.IntegerField(read_only=True)
    quantite_retournable = serializers.IntegerField(read_only=True)
    # Lesbare Bezeichnung für die Shop-Verwaltung (2026-11-02): bisher kannte die Oberfläche nur
    # die Varianten-ID und konnte nicht zeigen, WAS bestellt wurde.
    produit_nom = serializers.CharField(source="variante.produit.nom", read_only=True)
    variante_label = serializers.SerializerMethodField()

    def get_variante_label(self, obj) -> str:
        v = obj.variante
        return " ".join(x for x in (v.taille, v.couleur) if x)

    class Meta:
        model = LigneCommande
        fields = [
            "id",
            "variante",
            "produit_nom",
            "variante_label",
            "quantite",
            "prix_unitaire",
            "sous_total",
            "quantite_offerte",
            "pourcentage_reduction_quantite",
            "reduction_quantite",
            "sous_total_net",
            "quantite_retournee",
            "quantite_retournable",
        ]
        read_only_fields = fields


class RetourSerializer(serializers.ModelSerializer):
    class Meta:
        model = Retour
        fields = [
            "id",
            "commande",
            "ligne_commande",
            "quantite",
            "motif",
            "commentaire",
            "enregistre_par",
            "created_at",
        ]
        read_only_fields = ["id", "enregistre_par", "created_at"]

    def validate(self, attrs):
        commande = attrs["commande"]
        ligne_commande = attrs["ligne_commande"]
        quantite = attrs["quantite"]

        if ligne_commande.commande_id != commande.id:
            raise serializers.ValidationError(
                {"ligne_commande": "Cette ligne n'appartient pas à la commande indiquée."}
            )
        if commande.statut not in STATUTS_RETOURNABLES:
            raise serializers.ValidationError(
                {
                    "commande": (
                        "Une commande annulée ou remboursée a déjà eu son stock intégralement "
                        "restitué — enregistrer un retour créerait un double comptage "
                        f"(statut actuel : {commande.get_statut_display()})."
                    )
                }
            )
        # Re-vérifié dans la vue sous verrou (SELECT FOR UPDATE) : ce contrôle ici évite un
        # aller-retour serveur inutile pour le cas non concurrent, la vue reste seule source
        # de vérité transactionnelle (même principe que PasserCommandeSerializer/CLAUDE.md §8).
        if quantite > ligne_commande.quantite_retournable:
            raise serializers.ValidationError(
                {
                    "quantite": (
                        "Quantité supérieure à ce qui reste retournable pour cette ligne "
                        f"({ligne_commande.quantite_retournable})."
                    )
                }
            )
        return attrs


class LigneRetourLotSerializer(serializers.Serializer):
    """Une ligne du lot — voir `RetourLotSerializer` ci-dessous."""

    ligne_commande = serializers.PrimaryKeyRelatedField(queryset=LigneCommande.objects.all())
    quantite = serializers.IntegerField(min_value=1)


class RetourLotSerializer(serializers.Serializer):
    """Payload de `RetourViewSet.lot` (ajouté le 2026-09-29, demande utilisateur : "für Retoure
    soll es möglich sein, Mengen pro Varianten einzugeben") — jamais persisté directement : la
    vue s'en sert pour valider l'entrée puis crée un `Retour` par ligne (même `motif`/
    `commentaire` pour tout le lot, voir views.RetourViewSet.lot), sous le même principe de
    verrouillage transactionnel que `RetourViewSet.perform_create`/`CommandeViewSet.passer`
    (CLAUDE.md §8). Remplace un enregistrement ligne par ligne (un appel à `RetourViewSet.create`
    par variante) par un seul appel couvrant plusieurs variantes de la même commande à la fois —
    `RetourViewSet.create` (un seul `Retour`) reste disponible et inchangé pour l'usage simple."""

    commande = serializers.PrimaryKeyRelatedField(queryset=Commande.objects.all())
    motif = serializers.ChoiceField(choices=MotifRetour.choices)
    commentaire = serializers.CharField(required=False, allow_blank=True, default="")
    lignes = LigneRetourLotSerializer(many=True)

    def validate_lignes(self, value):
        if not value:
            raise serializers.ValidationError("Au moins une ligne doit avoir une quantité.")
        ids = [ligne["ligne_commande"].id for ligne in value]
        if len(ids) != len(set(ids)):
            raise serializers.ValidationError(
                "Une même ligne de commande ne peut apparaître qu'une fois dans le lot."
            )
        return value

    def validate(self, attrs):
        commande = attrs["commande"]
        if commande.statut not in STATUTS_RETOURNABLES:
            raise serializers.ValidationError(
                {
                    "commande": (
                        "Une commande annulée ou remboursée a déjà eu son stock intégralement "
                        "restitué — enregistrer un retour créerait un double comptage "
                        f"(statut actuel : {commande.get_statut_display()})."
                    )
                }
            )
        for ligne in attrs["lignes"]:
            ligne_commande = ligne["ligne_commande"]
            if ligne_commande.commande_id != commande.id:
                raise serializers.ValidationError(
                    {"lignes": "Une ligne n'appartient pas à la commande indiquée."}
                )
            # Re-vérifié dans la vue sous verrou (SELECT FOR UPDATE) — même principe que
            # RetourSerializer.validate ci-dessus, ce contrôle évite un aller-retour serveur
            # inutile pour le cas non concurrent.
            if ligne["quantite"] > ligne_commande.quantite_retournable:
                raise serializers.ValidationError(
                    {
                        "lignes": (
                            f"Quantité supérieure à ce qui reste retournable pour « "
                            f"{ligne_commande.variante} » ({ligne_commande.quantite_retournable})."
                        )
                    }
                )
        return attrs


class CommandeSerializer(TeilzahlungsFelder, serializers.ModelSerializer):
    teil_quelle = "commande"

    lignes = LigneCommandeSerializer(many=True, read_only=True)
    retours = RetourSerializer(many=True, read_only=True)
    montant_du = serializers.DecimalField(max_digits=8, decimal_places=2, read_only=True)
    #: Zahlung noch zu bestätigen (auch bei verschickten, wieder geöffneten Bestellungen).
    zahlung_offen = serializers.SerializerMethodField()

    class Meta:
        model = Commande
        fields = [
            "id",
            "numero_commande",
            "membre",
            "nom_destinataire",
            "adresse_livraison",
            "code_postal_livraison",
            "ville_livraison",
            "pays_livraison",
            "telephone_livraison",
            "montant_total",
            "bon_achat",
            "montant_bon_achat",
            "montant_du",
            "statut",
            "mode_paiement",
            "date_paiement_confirme",
            "zahlung_offen",
            "teil_bezahlt",
            "korrektur_offen",
            "sofort_ruecksetzbar",
            "paiement_confirme_par",
            "reference_paiement",
            "zahlung_bis",
            "numero_suivi",
            "transporteur",
            "date_expedition",
            "lignes",
            "retours",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_zahlung_offen(self, commande) -> bool:
        from .zahlungen import VERSCHICKT, zahlung_offen

        if commande.date_paiement_confirme:
            return False
        if commande.statut in VERSCHICKT:
            return zahlung_offen(commande)
        return commande.statut == StatutCommande.EN_ATTENTE


class ConfirmerPaiementCommandeSerializer(serializers.Serializer):
    """Entrée de POST /boutique/commandes/{id}/confirmer-paiement/ — Directeur Financier+,
    même principe que Cotisation.marquer_payee/AHM-53 (voir permissions.py).

    `date_paiement` (ajouté le 2026-09-29, demande utilisateur : "Bei Zahlungsbestätigung Im
    Modul [...] 'Shop Verwaltung' das Transaktionsdatum bei der Bestägigung hinzufügen")
    optionnel — même principe que apps.cotisations.serializers.MarquerPayeeSerializer : absent,
    `Commande.date_paiement_confirme` reste daté à `timezone.now()` (voir views.py)."""

    mode_paiement = serializers.ChoiceField(choices=ModePaiementCommande.choices)
    date_paiement = serializers.DateField(required=False, allow_null=True, default=None)

    def validate_date_paiement(self, value):
        if value and value > timezone.localdate():
            raise serializers.ValidationError(
                "La date de transaction ne peut pas être dans le futur."
            )
        return value


class InitierPaiementEnLigneCommandeSerializer(serializers.Serializer):
    """Entrée de POST /boutique/commandes/{id}/initier-paiement-en-ligne/ (ajouté le
    2026-09-17, même principe que Cotisation/AHM-46) — réservé au propriétaire de la commande.

    Contrairement à Cotisation.mode_paiement (qui distingue déjà carte/paypal/virement dès la
    création), ModePaiementCommande.EN_LIGNE ne distingue pas la passerelle : le choix se fait
    ici, au moment où le membre initie réellement le paiement."""

    passerelle = serializers.ChoiceField(choices=["stripe", "paypal"])


class ExpedierCommandeSerializer(serializers.Serializer):
    """Entrée de POST /boutique/commandes/{id}/expedier/ — Directeur Financier+.

    `nacherfassement=True` (demande utilisateur du 2026-09-15) autorise l'action à sauter
    directement à EXPEDIEE pour une commande dont le paiement n'a jamais été confirmé dans le
    système (gérée hors flux normal) — `mode_paiement` devient alors obligatoire, puisque
    confirmer_paiement n'aura jamais été appelée pour cette commande (voir CommandeViewSet).
    """

    numero_suivi = serializers.CharField(max_length=100)
    transporteur = serializers.CharField(max_length=100, required=False, allow_blank=True)
    date_expedition = serializers.DateTimeField(required=False)
    nacherfassement = serializers.BooleanField(default=False)
    mode_paiement = serializers.ChoiceField(choices=ModePaiementCommande.choices, required=False)

    def validate_date_expedition(self, value):
        if value > timezone.now():
            raise serializers.ValidationError("La date d'expédition ne peut pas être future.")
        return value

    def validate(self, attrs):
        if attrs.get("nacherfassement") and not attrs.get("mode_paiement"):
            raise serializers.ValidationError(
                {
                    "mode_paiement": (
                        "Le mode de paiement doit être précisé pour une saisie rétroactive "
                        "(le paiement de cette commande n'a jamais été confirmé)."
                    )
                }
            )
        return attrs


class LigneCommandeEntreeSerializer(serializers.Serializer):
    """Une ligne du panier envoyée par le client — seule la quantité et l'identité de la
    variante sont prises en compte ; aucun prix n'est jamais accepté en entrée, à une exception
    près : `montant`, requis UNIQUEMENT pour une ligne portant sur un produit
    `type_produit=BON_ACHAT` (demande utilisateur du 2026-09-23, achat de bon d'achat intégré au
    catalogue) — c'est le montant choisi par l'acheteur pour CE bon, revalidé contre
    bon_achat_montant_min/max dans PasserCommandeSerializer.validate_lignes (jamais fait confiance
    tel quel, CLAUDE.md §8)."""

    variante = serializers.PrimaryKeyRelatedField(queryset=VarianteProduit.objects.all())
    quantite = serializers.IntegerField(min_value=1)
    montant = serializers.DecimalField(max_digits=8, decimal_places=2, required=False)


class PasserCommandeSerializer(serializers.Serializer):
    """Entrée de l'action `passer` — voir CommandeViewSet.passer pour le calcul de prix et
    le verrouillage de stock atomiques (SELECT FOR UPDATE)."""

    lignes = LigneCommandeEntreeSerializer(many=True)
    # Release 6 : Lieferadresse nur Pflicht, wenn der Warenkorb nicht ausschließlich aus
    # abzuholenden Reservierungsartikeln besteht (siehe validate).
    nom_destinataire = serializers.CharField(max_length=200, required=False)
    adresse_livraison = serializers.CharField(max_length=255, required=False)
    code_postal_livraison = serializers.CharField(max_length=10, required=False)
    ville_livraison = serializers.CharField(max_length=100, required=False)
    pays_livraison = serializers.CharField(max_length=100, default="Allemagne")
    telephone_livraison = serializers.CharField(max_length=30, required=False, allow_blank=True)
    # Code de bon d'achat optionnel (demande utilisateur du 2026-09-23) — la validité (existe,
    # ACTIF, non expiré, solde>0) n'est vérifiée que sous verrou dans CommandeViewSet.passer,
    # jamais ici : un code peut être consommé par une commande concurrente entre la validation du
    # serializer et l'exécution de la vue (même raison que le stock, voir CLAUDE.md §8).
    code_bon_achat = serializers.CharField(max_length=20, required=False, allow_blank=True)

    def validate(self, attrs):
        lignes = attrs.get("lignes") or []
        nur_abholung = bool(lignes) and all(
            z["variante"].produit.reservierung_modus == ReservierungsModus.RESERVIEREN_UND_BEZAHLEN
            for z in lignes
        )
        attrs["nur_abholung"] = nur_abholung
        if not nur_abholung:
            fehlend = {
                feld: "Ce champ est obligatoire."
                for feld in (
                    "nom_destinataire",
                    "adresse_livraison",
                    "code_postal_livraison",
                    "ville_livraison",
                )
                if not attrs.get(feld)
            }
            if fehlend:
                raise serializers.ValidationError(fehlend)
        return attrs

    def validate_lignes(self, lignes):
        if not lignes:
            raise serializers.ValidationError("Le panier ne peut pas être vide.")
        variantes_vues = set()
        for ligne in lignes:
            variante = ligne["variante"]
            if variante.id in variantes_vues:
                raise serializers.ValidationError(
                    "Chaque variante ne doit apparaître qu'une seule fois dans le panier."
                )
            variantes_vues.add(variante.id)
            if variante.produit.statut != "publie":
                raise serializers.ValidationError(
                    f"Le produit « {variante.produit.nom} » n'est plus disponible."
                )
            # Montant libre requis (et borné) UNIQUEMENT pour un bon d'achat (demande
            # utilisateur du 2026-09-23) — voir LigneCommandeEntreeSerializer/CLAUDE.md §8, le
            # montant final reste de toute façon revalidé ici, jamais fait confiance tel quel.
            est_bon_achat = variante.produit.type_produit == TypeProduit.BON_ACHAT
            montant = ligne.get("montant")
            if est_bon_achat:
                if montant is None:
                    raise serializers.ValidationError(
                        f"Un montant est requis pour le bon d'achat « {variante.produit.nom} »."
                    )
                if montant < bon_achat_montant_min() or montant > bon_achat_montant_max():
                    raise serializers.ValidationError(
                        "Le montant d'un bon d'achat doit être compris entre "
                        f"{bon_achat_montant_min()} € et {bon_achat_montant_max()} €."
                    )
            elif montant is not None:
                raise serializers.ValidationError(
                    f"Le montant ne s'applique qu'aux bons d'achat (« {variante.produit.nom} » "
                    "a un prix catalogue fixe)."
                )
        return lignes


class VendreEspecesCommandeSerializer(serializers.Serializer):
    """Entrée de l'action `vendre-especes` (ajoutée le 2026-09-21, retour utilisateur :
    "Shop-Artikel soll für Artikel aus Boutique sein", formulaire "Barzahlung eintragen") —
    vente au comptoir/vereinfachter Kassenverkauf réservée au Directeur Financier/Admin App :
    contrairement à `passer`, aucune adresse de livraison n'est demandée (retrait en main
    propre, voir CommandeViewSet.vendre_especes qui renseigne des valeurs de livraison
    fictives), mais le stock reste décrémenté atomiquement de la même façon (SELECT FOR
    UPDATE)."""

    membre = serializers.PrimaryKeyRelatedField(queryset=Membre.objects.all())
    variante = serializers.PrimaryKeyRelatedField(queryset=VarianteProduit.objects.all())
    quantite = serializers.IntegerField(min_value=1, default=1)
    # Montant libre requis pour la vente au comptoir d'un bon d'achat — même règle que
    # LigneCommandeEntreeSerializer côté `passer` (demande utilisateur du 2026-09-23, un
    # Gutschein peut aussi se vendre en espèces au comptoir).
    montant = serializers.DecimalField(max_digits=8, decimal_places=2, required=False)

    def validate_variante(self, variante):
        if variante.produit.statut != "publie":
            raise serializers.ValidationError(
                f"Le produit « {variante.produit.nom} » n'est plus disponible."
            )
        return variante

    def validate(self, attrs):
        variante = attrs["variante"]
        montant = attrs.get("montant")
        est_bon_achat = variante.produit.type_produit == TypeProduit.BON_ACHAT
        if est_bon_achat:
            if montant is None:
                raise serializers.ValidationError(
                    {
                        "montant": (
                            "Un montant est requis pour le bon d'achat "
                            f"« {variante.produit.nom} »."
                        )
                    }
                )
            if montant < bon_achat_montant_min() or montant > bon_achat_montant_max():
                raise serializers.ValidationError(
                    {
                        "montant": (
                            "Le montant d'un bon d'achat doit être compris entre "
                            f"{bon_achat_montant_min()} € et {bon_achat_montant_max()} €."
                        )
                    }
                )
        elif montant is not None:
            raise serializers.ValidationError(
                {
                    "montant": (
                        f"Le montant ne s'applique qu'aux bons d'achat (« {variante.produit.nom} » "
                        "a un prix catalogue fixe)."
                    )
                }
            )
        return attrs


class ChangerStatutCommandeSerializer(serializers.Serializer):
    """Entrée de POST /boutique/commandes/{id}/changer-statut/ — Bureau Admin+."""

    statut = serializers.ChoiceField(choices=StatutCommande.choices)


# --- Bons d'achat (demande utilisateur du 2026-09-23, voir docstring de tête de models.py) ---


class BonAchatSerializer(serializers.ModelSerializer):
    utilisable = serializers.BooleanField(read_only=True)
    est_expire = serializers.BooleanField(read_only=True)

    class Meta:
        model = BonAchat
        fields = [
            "id",
            "code",
            "montant_initial",
            "solde",
            "statut",
            "achete_par",
            "mode_paiement",
            "date_paiement_confirme",
            "paiement_confirme_par",
            "reference_paiement",
            "date_expiration",
            "utilisable",
            "est_expire",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class VerifierBonAchatSerializer(serializers.Serializer):
    """Entrée de POST /boutique/bons-achat/verifier/ — vérification d'un code sans le
    consommer, pour l'aperçu au checkout (voir PanierCommandePage frontend)."""

    code = serializers.CharField(max_length=20)


class BonAchatVerificationSerializer(serializers.ModelSerializer):
    """Sortie de `verifier` — volontairement plus restreinte que BonAchatSerializer : n'importe
    quel détenteur du code peut interroger cet endpoint (c'est le principe même d'un bon
    d'achat, transmissible), il n'a donc jamais à voir l'identité de l'acheteur d'origine
    (`achete_par`) ni les détails de paiement."""

    utilisable = serializers.BooleanField(read_only=True)

    class Meta:
        model = BonAchat
        fields = ["code", "solde", "statut", "date_expiration", "utilisable"]
        read_only_fields = fields


class ReservierungSerializer(serializers.ModelSerializer):
    """Reservierung (Release 4). Schreibbar sind nur produit/variante/quantite/bemerkung; das
    Mitglied ist immer der angemeldete Benutzer, der Status ändert sich nur über Aktionen."""

    produit_nom = serializers.CharField(source="produit.nom", read_only=True)
    variante_label = serializers.SerializerMethodField()
    membre_info = serializers.SerializerMethodField()

    class Meta:
        model = Reservierung
        fields = [
            "id", "produit", "produit_nom", "variante", "variante_label", "membre",
            "membre_info", "quantite", "statut", "bemerkung", "created_at",
        ]  # fmt: skip
        read_only_fields = ["id", "membre", "statut", "created_at"]

    def get_variante_label(self, obj) -> str:
        if obj.variante is None:
            return ""
        return " / ".join(filter(None, [obj.variante.taille, obj.variante.couleur]))

    def get_membre_info(self, obj) -> dict:
        m = obj.membre
        return {"id": str(m.id), "prenom": m.prenom, "nom": m.nom, "email": m.email}

    def validate(self, attrs):
        produit = attrs["produit"]
        variante = attrs.get("variante")
        if produit.statut != "publie":
            raise serializers.ValidationError({"produit": "Das Produkt ist nicht verfügbar."})
        if produit.reservierung_modus != ReservierungsModus.NUR_RESERVIEREN:
            raise serializers.ValidationError(
                {"produit": "Dieses Produkt kann nicht reserviert werden."}
            )
        if variante is not None and variante.produit_id != produit.id:
            raise serializers.ValidationError({"variante": "Variante passt nicht zum Produkt."})
        if variante is None and produit.variantes.count() > 1:
            raise serializers.ValidationError({"variante": "Bitte eine Variante wählen."})
        if attrs["quantite"] < 1:
            raise serializers.ValidationError({"quantite": "Mindestens 1."})
        return attrs


class PanierReservierungZeileSerializer(serializers.Serializer):
    variante = serializers.PrimaryKeyRelatedField(
        queryset=VarianteProduit.objects.select_related("produit").filter(
            produit__statut=StatutProduit.PUBLIE
        )
    )
    quantite = serializers.IntegerField(min_value=1, max_value=999)


class PanierReservierungSerializer(serializers.Serializer):
    """Eingabe der Warenkorb-Reservierung: der komplette aktuelle Warenkorb (leere Liste =
    alles freigeben)."""

    lignes = PanierReservierungZeileSerializer(many=True, allow_empty=True, max_length=100)

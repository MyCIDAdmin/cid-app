"""
Serializers — app membres.

Masquage CIN/passeport (SCD §2.3, A01/A02 — "Lecture CIN d'un autre membre
(IDOR)" listé comme risque critique) : par défaut, cin/passeport ne sont
renvoyés en clair par l'API que pour le rôle RH et au-dessus, ou pour le
membre consultant sa propre fiche. Dans tous les autres cas, seuls les 3
derniers caractères sont visibles (même convention que admin.py :
MembreAdmin.cin_masque).
"""

from rest_framework import serializers

from apps.accounts import alter
from apps.communaute.validators import valider_et_reencoder_photo
from apps.rbac.models import NiveauAcces
from apps.rbac.services import has_admin_page_access

from .models import Membre, Pays


def _mask(value):
    if not value:
        return None
    return f"•••••{value[-3:]}" if len(value) > 3 else "•••"


def _eigene_fiche(user, membre) -> bool:
    return bool(getattr(user, "is_authenticated", False)) and membre.user_id == user.id


_OHNE_ANGEBOT = {"annulee", "expiree", "rabais_refuse"}


class MembreListSerializer(serializers.ModelSerializer):
    """Vue liste — champs allégés (pas d'adresse complète), CIN toujours masqué
    (jamais nécessaire pour un simple listing, réduit la surface d'exposition)."""

    cin_masque = serializers.SerializerMethodField()
    # Point 7.2 (2026-10-06) : offre de la souscription la plus récente (payée en priorité),
    # lue depuis le prefetch `souscriptions_recentes` de MembreViewSet.get_queryset.
    offre_actuelle = serializers.SerializerMethodField()

    class Meta:
        model = Membre
        fields = [
            "id",
            "numero_membre",
            "prenom",
            "nom",
            "email",
            "pays",
            "ville_de",
            "land_de",
            "statut",
            "date_adhesion",
            "cin_masque",
            "offre_actuelle",
        ]

    def get_cin_masque(self, obj):
        return _mask(obj.cin)

    def get_offre_actuelle(self, obj):
        souscriptions = getattr(obj, "souscriptions_recentes", None)
        if souscriptions is None:
            return None
        # Storniert, abgelaufen oder Rabatt abgelehnt : keine aktuelle Mitgliedschaft mehr.
        gueltig = [s for s in souscriptions if s.statut not in _OHNE_ANGEBOT]
        payees = [s for s in gueltig if s.statut == "payee"]
        choisie = (payees or gueltig or [None])[0]
        if choisie is None:
            return None
        return {"nom": choisie.offre.nom, "annee": choisie.campagne.annee, "statut": choisie.statut}


class MembreSerializer(serializers.ModelSerializer):
    """Vue détail (retrieve/create/update). cin/passeport sont acceptés en
    écriture par tout appelant autorisé à créer/modifier (RH+, voir
    MembrePermission), mais démasqués en lecture uniquement pour RH+ ou le
    propriétaire de la fiche — voir to_representation.

    AHM-51 : un Membre peut désormais modifier sa propre fiche (voir
    MembrePermission), mais uniquement ses champs personnels — les champs
    administratifs listés ci-dessous restent lisibles mais verrouillés en
    écriture pour lui (__init__ les repasse en read_only). "statut" a de
    toute façon sa propre action dédiée RH+ (changer_statut) ; l'ouvrir ici
    en écriture pour un Membre contournerait cette règle.
    """

    _CHAMPS_ADMINISTRATIFS = ("user", "statut", "date_adhesion")

    class Meta:
        model = Membre
        fields = [
            "id",
            "user",
            "numero_membre",
            "prenom",
            "nom",
            "date_naissance",
            "sexe",
            "email",
            "telephone",
            "cin",
            "passeport",
            "pays",
            "adresse_de",
            "code_postal_de",
            "ville_de",
            "land_de",
            "ville_origine_tn",
            "gouvernorat_tn",
            "statut",
            "date_adhesion",
            "photo",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "numero_membre", "created_at", "updated_at"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        user = getattr(request, "user", None) if request else None
        if user is not None and getattr(user, "is_authenticated", False):
            if not has_admin_page_access(
                user, "page_membres", required=NiveauAcces.LECTURE_ECRITURE
            ):
                for champ in self._CHAMPS_ADMINISTRATIFS:
                    self.fields[champ].read_only = True

    def validate_date_naissance(self, value):
        """Das eigene Datum darf niemand auf unter 18 setzen (Zugang ab 18, accounts.alter). Das
        Büro darf Minderjährige weiter berichtigen."""
        request = self.context.get("request")
        if (
            self.instance is not None
            and request is not None
            and self.instance.user_id == request.user.pk
            and value != self.instance.date_naissance
        ):
            return alter.volljaehrig(value)
        return alter.plausibel(value)

    def validate_user(self, value):
        if value is None:
            return value
        qs = Membre.objects.filter(user=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError(
                "Ce compte utilisateur est déjà associé à un autre membre."
            )
        return value

    def validate(self, attrs):
        pays = attrs.get("pays", getattr(self.instance, "pays", Pays.ALLEMAGNE))
        erreurs = {}
        if pays == Pays.ALLEMAGNE:
            adresse_de = attrs.get("adresse_de", getattr(self.instance, "adresse_de", ""))
            ville_de = attrs.get("ville_de", getattr(self.instance, "ville_de", ""))
            if not (adresse_de or "").strip():
                erreurs["adresse_de"] = "Ce champ est requis pour un membre résidant en Allemagne."
            if not (ville_de or "").strip():
                erreurs["ville_de"] = "Ce champ est requis pour un membre résidant en Allemagne."
        # CIN ni passeport ne sont requis isolément (retour utilisateur du 2026-09-28, point 5 —
        # même règle qu'à l'inscription libre-service, voir RegisterSerializer.validate), mais au
        # moins l'un des deux doit être renseigné.
        cin = attrs.get("cin", getattr(self.instance, "cin", ""))
        passeport = attrs.get("passeport", getattr(self.instance, "passeport", ""))
        if not (cin or "").strip() and not (passeport or "").strip():
            erreurs["cin"] = "Ausweisnummer (CIN) oder Passnummer ist erforderlich."
        if erreurs:
            raise serializers.ValidationError(erreurs)
        return attrs

    def validate_photo(self, value):
        """Photo de profil (ajoutée le 2026-09-28, retour utilisateur : "zu dem Profile darf der
        User sein Bild hochladen") — même validateur que les autres uploads d'image du projet
        (albums, événements : CLAUDE.md §8 "Uploads : validation MIME (python-magic) + whitelist
        d'extensions") plutôt qu'un `ImageField` nu qui ne vérifierait que l'extension déclarée :
        magic bytes réels, ré-encodage Pillow (supprime l'EXIF), garde-fou bombe de
        décompression. `value` est déjà un fichier (pas encore enregistré) à ce stade du cycle
        DRF — voir valider_et_reencoder_photo pour le détail."""
        return valider_et_reencoder_photo(value)

    def to_internal_value(self, data):
        """Kommt eine verdeckte Nummer unverändert zurück, bleibt die gespeicherte bestehen."""
        if self.instance is not None:
            verdeckt = {
                feld
                for feld in ("cin", "passeport")
                if data.get(feld) and data.get(feld) == _mask(getattr(self.instance, feld))
            }
            if verdeckt:
                data = {k: v for k, v in data.items() if k not in verdeckt}
        return super().to_internal_value(data)

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get("request")
        user = getattr(request, "user", None)
        # Voll sichtbar nur für die Person selbst ; die Verwaltung ruft die Nummern einzeln ab
        # (MembreViewSet.ausweis), damit jede Einsicht im Protokoll steht.
        if not _eigene_fiche(user, instance):
            data["cin"] = _mask(instance.cin)
            data["passeport"] = _mask(instance.passeport) if instance.passeport else None
        return data

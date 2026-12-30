from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.utils import timezone
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenRefreshSerializer

from apps.membres.models import Bundesland, Membre, Pays, Sexe, StatutMembre

from . import alter, services
from .models import Role
from .zustimmung import FASSUNG

User = get_user_model()


TOUR_STATUS = ("offen", "abgeschlossen", "uebersprungen", "nie_mehr")
TOUR_FELDER = {"status", "verwaltung_status", "spaeter_bis", "hinweise", "hinweise_aus", "version"}


def _tour_gueltig(wert):
    """Merker der Erste-Schritte-Tour (Willkommensfenster, Rundgänge, Seitenhinweise) : nur
    technische Zustände, keine Inhalte — strikt begrenzt, damit das Feld nicht missbraucht wird."""
    if not isinstance(wert, dict) or set(wert) - TOUR_FELDER:
        return False
    for feld in ("status", "verwaltung_status"):
        if feld in wert and wert[feld] not in TOUR_STATUS:
            return False
    if "spaeter_bis" in wert:
        datum = wert["spaeter_bis"]
        if not (isinstance(datum, str) and len(datum) == 10 and datum[4] == "-" == datum[7]):
            return False
    if "hinweise" in wert:
        hinweise = wert["hinweise"]
        if not (
            isinstance(hinweise, list)
            and len(hinweise) <= 100
            and all(isinstance(h, str) and 0 < len(h) <= 40 for h in hinweise)
        ):
            return False
    if "hinweise_aus" in wert and not isinstance(wert["hinweise_aus"], bool):
        return False
    if "version" in wert and not (
        isinstance(wert["version"], int)
        and not isinstance(wert["version"], bool)
        and 0 < wert["version"] < 1000
    ):
        return False
    return True


# Erlaubte Anzeige-Präferenzen (User.ui_praeferenzen) mit Wert-Validator.
UI_PRAEFERENZEN_SCHEMA = {
    "theme": lambda v: v in ("light", "dark"),
    "sidebar_collapsed": lambda v: isinstance(v, bool),
    "kalender_wochenmail": lambda v: isinstance(v, bool),
    # Geburtstagsgruß per E-Mail (Release 32) : an, solange nicht ausdrücklich abgeschaltet.
    "geburtstagsgruss": lambda v: isinstance(v, bool),
    # „Neu dabei“ auf der Startseite (Vorschlag B) : nur nach ausdrücklicher Zustimmung, sonst aus.
    "neu_dabei_zeigen": lambda v: isinstance(v, bool),
    # Erste Schritte (Willkommensfenster, Rundgänge, Seitenhinweise) : siehe _tour_gueltig.
    "tour": _tour_gueltig,
    "kalender_ansichten": lambda v: (
        isinstance(v, list)
        and 0 < len(v) <= 3
        and all(a in ("verein", "buero", "meine") for a in v)
    ),
}


class UserSerializer(serializers.ModelSerializer):
    """Représentation du User renvoyée par /auth/login/, /auth/2fa/verify/ et
    /auth/me/. prenom/nom (AHM-52) viennent de la fiche Membre liée quand
    elle existe — un compte sans fiche (superuser, RH créé hors
    auto-inscription) renvoie simplement des chaînes vides, à charge du
    frontend de retomber sur l'email dans ce cas (cf DashboardPage).

    statut_membre (ajouté le 2026-09-26, plan "Öffentliche mycid.org-Startseite" section A) :
    le statut ACTIF/EN_ATTENTE/INACTIF de la fiche Membre liée — permet à HomeRoute.tsx de
    décider si un utilisateur connecté doit voir la nouvelle page d'accueil publique (statut
    non-actif, traité comme un visiteur) ou son tableau de bord habituel (statut actif). `None`
    pour un compte sans fiche Membre (superuser, RH créé hors auto-inscription) — HomeRoute
    traite ce cas comme un accès non restreint (voir docstring frontend), jamais comme un
    visiteur, pour ne pas priver un compte de gestion de la sidebar."""

    prenom = serializers.SerializerMethodField()
    nom = serializers.SerializerMethodField()
    statut_membre = serializers.SerializerMethodField()
    ist_fan = serializers.SerializerMethodField()
    # ok | fehlt | unter_18 (alter.py) : die App zeigt sonst nur die Altersseite.
    alter_status = serializers.SerializerMethodField()
    ui_praeferenzen = serializers.JSONField(required=False)

    def validate_ui_praeferenzen(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError("Ein Objekt wird erwartet.")
        unbekannt = set(value) - set(UI_PRAEFERENZEN_SCHEMA)
        if unbekannt:
            raise serializers.ValidationError(f"Unbekannte Einstellungen: {sorted(unbekannt)}")
        for key, wert in value.items():
            if not UI_PRAEFERENZEN_SCHEMA[key](wert):
                raise serializers.ValidationError(f"Ungültiger Wert für {key}.")
        return value

    def update(self, instance, validated_data):
        # Teil-Updates mergen, damit z. B. {"theme": "dark"} die übrigen Werte nicht löscht.
        if "ui_praeferenzen" in validated_data:
            validated_data["ui_praeferenzen"] = {
                **(instance.ui_praeferenzen or {}),
                **validated_data["ui_praeferenzen"],
            }
        return super().update(instance, validated_data)

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "role",
            "langue_preferee",
            "ui_praeferenzen",
            "is_active",
            "require_2fa",
            "created_at",
            "prenom",
            "nom",
            "statut_membre",
            "ist_fan",
            "alter_status",
        ]
        # `email` ist schreibgeschützt (2026-10-07, Sicherheitsprüfung) : sonst genügt ein
        # gestohlenes Access-Token, um per PATCH /auth/me/ die Login-/Reset-Adresse umzubiegen.
        read_only_fields = [
            "id",
            "email",
            "role",
            "is_active",
            "require_2fa",
            "created_at",
            "prenom",
            "nom",
            "statut_membre",
        ]

    def get_prenom(self, obj):
        person = getattr(obj, "membre", None) or getattr(obj, "fan_profil", None)
        return person.prenom if person is not None else ""

    def get_nom(self, obj):
        person = getattr(obj, "membre", None) or getattr(obj, "fan_profil", None)
        return person.nom if person is not None else ""

    def get_statut_membre(self, obj):
        return obj.membre.statut if hasattr(obj, "membre") else None

    def get_alter_status(self, obj):
        return alter.status(obj)

    def get_ist_fan(self, obj):
        """Fan-Konto (Release 29) : Fan-Profil und noch keine Mitgliedsfiche."""
        return hasattr(obj, "fan_profil") and not hasattr(obj, "membre")


class RegisterSerializer(serializers.Serializer):
    """
    Inscription membre (FDD §3.1, F-002, AHM-50) — reprend exactement les
    champs du mockup `#sc-register` : au-delà du compte de connexion, la
    fiche Membre complète (identité, CIN, contact, adresse) est saisie dès
    l'inscription et créée en même temps que le `User`, statut `en_attente`
    (RegistrationDecision.EN_ATTENTE côté User, StatutMembre.EN_ATTENTE côté
    Membre). Le compte reste inactif et non visible de RH tant que l'email
    n'est pas confirmé (voir RegisterConfirmSerializer) — l'activation
    définitive nécessite ensuite la validation d'un rôle RH ou Admin
    (AHM-48). L'inscription libre-service ne concerne que des membres
    résidant en Allemagne (mockup #sc-register n'a pas de sélecteur de
    pays) — `pays` est donc toujours DE ; conservation des données en cas
    de refus RH : voir apps.accounts.views.RefuseRegistrationView.
    """

    # --- Compte utilisateur ---
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, validators=[validate_password])
    langue_preferee = serializers.ChoiceField(
        choices=[("fr", "Français"), ("de", "Deutsch"), ("ar", "العربية")], default="fr"
    )
    consentement_rgpd = serializers.BooleanField(write_only=True)
    volljaehrig = serializers.BooleanField(write_only=True, validators=[alter.bestaetigt])

    # --- Identité ---
    prenom = serializers.CharField(max_length=100)
    nom = serializers.CharField(max_length=100)
    date_naissance = serializers.DateField(validators=[alter.volljaehrig])
    sexe = serializers.ChoiceField(choices=Sexe.choices, default=Sexe.NON_RENSEIGNE, required=False)

    # --- Pièces d'identité (chiffrées au repos par Membre.cin/passeport) ---
    # Ni l'un ni l'autre n'est requis isolément depuis le 2026-09-28 (retour utilisateur : "Im
    # Registrierungsformular ist 'Ausweisnummer (CIN)' kein Pflichtfeld. Um mitglieder zu werden
    # ist aber entweder 'Ausweisnummer (CIN)' oder 'Passnummer' erforderlich") — la règle "au
    # moins l'un des deux" est appliquée dans validate() ci-dessous.
    cin = serializers.CharField(max_length=50, required=False, allow_blank=True)
    passeport = serializers.CharField(max_length=50, required=False, allow_blank=True)

    # --- Contact ---
    telephone = serializers.CharField(max_length=30)

    # --- Adresse en Allemagne ---
    adresse_de = serializers.CharField(max_length=255)
    code_postal_de = serializers.CharField(max_length=10, required=False, allow_blank=True)
    ville_de = serializers.CharField(max_length=100)
    land_de = serializers.ChoiceField(choices=Bundesland.choices, required=False, allow_blank=True)

    # --- Origine Tunisie (facultatif) ---
    ville_origine_tn = serializers.CharField(max_length=100, required=False, allow_blank=True)
    gouvernorat_tn = serializers.CharField(max_length=100, required=False, allow_blank=True)

    # --- Einladung ins Familienpaket (optional) : die Adresse muss zur Einladung passen ---
    einladung_token = serializers.CharField(required=False, allow_blank=True, write_only=True)

    _membre_fields = (
        "prenom",
        "nom",
        "date_naissance",
        "sexe",
        "cin",
        "passeport",
        "telephone",
        "adresse_de",
        "code_postal_de",
        "ville_de",
        "land_de",
        "ville_origine_tn",
        "gouvernorat_tn",
    )

    def validate_email(self, value):
        value = User.objects.normalize_email(value)
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("Un compte existe déjà avec cet email.")
        return value

    def validate_consentement_rgpd(self, value):
        if not value:
            raise serializers.ValidationError(
                "Le consentement RGPD est requis pour créer un compte."
            )
        return value

    def validate(self, attrs):
        token = (attrs.get("einladung_token") or "").strip()
        attrs["einladung_token"] = token
        if token:
            from apps.adhesions.familie import einladung_fuer_registrierung

            if einladung_fuer_registrierung(token, attrs.get("email", "")) is None:
                raise serializers.ValidationError({"einladung_token": "Einladung ungültig."})
        return attrs

    # Demande utilisateur du 2026-10-06 (point 1.1) : CIN/passeport facultatifs à
    # l'inscription — exigés uniquement au moment de l'adhésion (voir
    # apps.adhesions.views._exiger_piece_identite).

    def create(self, validated_data):
        validated_data.pop("consentement_rgpd")
        validated_data.pop("volljaehrig")
        einladung_token = validated_data.pop("einladung_token", "")
        password = validated_data.pop("password")
        # .pop(field, "") : les champs optionnels absents du payload
        # (passeport, code_postal_de, land_de, ville_origine_tn,
        # gouvernorat_tn) n'apparaissent pas du tout dans validated_data —
        # Membre.<champ> accepte blank="" (blank=True côté modèle).
        membre_data = {field: validated_data.pop(field, "") for field in self._membre_fields}

        user = User(
            email=validated_data["email"],
            langue_preferee=validated_data["langue_preferee"],
            role=Role.MEMBRE,
            volljaehrig_bestaetigt_am=timezone.now(),
            zustimmung_am=timezone.now(),
            zustimmung_fassung=FASSUNG,
        )
        user.set_password(password)
        user.save()

        Membre.objects.create(
            user=user,
            email=user.email,
            pays=Pays.ALLEMAGNE,
            statut=StatutMembre.EN_ATTENTE,
            **membre_data,
        )
        if einladung_token:
            from apps.adhesions.familie import einladung_fuer_registrierung

            e = einladung_fuer_registrierung(einladung_token, user.email)
            if e is not None:
                e.registrierung_user = user
                e.save(update_fields=["registrierung_user"])
        return user


class RegisterConfirmSerializer(serializers.Serializer):
    """Confirmation du code à 6 chiffres reçu par email après l'inscription (AHM-50)."""

    email = serializers.EmailField()
    code = serializers.CharField(max_length=6, min_length=6)


class RegisterResendCodeSerializer(serializers.Serializer):
    email = serializers.EmailField()


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    device_fingerprint = serializers.CharField(required=False, allow_blank=True)
    # Distinct de `device_fingerprint` ci-dessus (qui sert uniquement à la détection "nouvel
    # appareil" du 2FA conditionnel, SCD §3.3, voir services.requires_2fa) — volontairement séparé
    # pour ne jamais interagir avec cette logique existante. `device_id` sert exclusivement à
    # "une seule session active par appareil" (task #218, 2026-09-24, voir
    # services.enforce_single_session_per_device). Un identifiant STABLE par navigateur
    # (généré une fois côté frontend et persisté), pas une empreinte technique.
    device_id = serializers.CharField(required=False, allow_blank=True)


class SendOTPSerializer(serializers.Serializer):
    login_ticket = serializers.CharField()


class Verify2FASerializer(serializers.Serializer):
    login_ticket = serializers.CharField()
    method = serializers.ChoiceField(choices=["totp", "email_otp"])
    code = serializers.CharField(max_length=6, min_length=6)


class TOTPSetupConfirmSerializer(serializers.Serializer):
    code = serializers.CharField(max_length=6, min_length=6)


class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()


class PasswordResetConfirmSerializer(serializers.Serializer):
    token = serializers.CharField()
    new_password = serializers.CharField(write_only=True, validators=[validate_password])


class UserManagementSerializer(serializers.ModelSerializer):
    """
    Liste/recherche des comptes utilisateurs pour la gestion des rôles (SCD
    §4.2 : `GET /admin/rôles/`, réservé Admin App) — sert à retrouver un
    compte (ex. après inscription libre-service + validation RH) avant de
    lui changer de rôle via ChangeUserRoleView. prenom/nom viennent de la
    fiche Membre liée quand elle existe, comme UserSerializer.
    """

    prenom = serializers.SerializerMethodField()
    nom = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "email", "role", "is_active", "created_at", "prenom", "nom"]
        read_only_fields = fields

    def get_prenom(self, obj):
        return obj.membre.prenom if hasattr(obj, "membre") else ""

    def get_nom(self, obj):
        return obj.membre.nom if hasattr(obj, "membre") else ""


class ChangeRoleSerializer(serializers.Serializer):
    """Changement de rôle d'un utilisateur (SCD §4.2/§8.1 — journalisé, voir
    apps.accounts.views.ChangeUserRoleView)."""

    role = serializers.ChoiceField(choices=Role.choices)


class PendingRegistrationSerializer(serializers.ModelSerializer):
    """
    Inscription libre-service en attente de décision RH/Admin (AHM-48).
    Depuis AHM-50 le formulaire d'inscription crée la fiche Membre associée
    en même temps que le compte — prénom/nom/ville viennent de là pour que
    RH puisse identifier la demande sans ouvrir une deuxième page.
    """

    prenom = serializers.SerializerMethodField()
    nom = serializers.SerializerMethodField()
    ville = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "langue_preferee",
            "created_at",
            "registration_decision",
            "registration_decided_at",
            "prenom",
            "nom",
            "ville",
        ]
        read_only_fields = fields

    def get_prenom(self, obj):
        return obj.membre.prenom if hasattr(obj, "membre") else ""

    def get_nom(self, obj):
        return obj.membre.nom if hasattr(obj, "membre") else ""

    def get_ville(self, obj):
        return obj.membre.ville_de if hasattr(obj, "membre") else ""


class PasswordChangeSerializer(serializers.Serializer):
    """Passwort ändern (Einstellungen unter "Mein Profil")."""

    current_password = serializers.CharField(write_only=True, trim_whitespace=False)
    new_password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate_new_password(self, value):
        from django.core.exceptions import ValidationError as DjangoValidationError

        try:
            validate_password(value, user=self.context["request"].user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(list(exc.messages))
        return value

    def validate(self, attrs):
        user = self.context["request"].user
        if not user.check_password(attrs["current_password"]):
            raise serializers.ValidationError(
                {"current_password": "Das aktuelle Passwort ist nicht korrekt."}
            )
        return attrs


class DeviceAwareTokenRefreshSerializer(TokenRefreshSerializer):
    """Übernimmt die DeviceSession auf das rotierte Refresh-Token (rotate_device_session)."""

    def validate(self, attrs):
        data = super().validate(attrs)
        if data.get("refresh"):
            services.rotate_device_session(attrs["refresh"], data["refresh"])
        return data

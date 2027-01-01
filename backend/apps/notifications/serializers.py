from rest_framework import serializers

from . import anlaesse
from .models import Notification, ParametresNotification


class ParametresNotificationSerializer(serializers.ModelSerializer):
    """Singleton (voir ParametresNotification.get_solo) — `modifie_par` est résolu par la vue
    (l'utilisateur courant), jamais par le client, même principe que ConfigurationRelanceSerializer
    côté apps.cotisations."""

    anlaesse = serializers.DictField(
        child=serializers.ChoiceField(choices=anlaesse.MODI), write_only=True
    )

    def validate_anlaesse(self, wert):
        if unbekannt := set(wert) - set(anlaesse.ANLAESSE):
            raise serializers.ValidationError(f"Unbekannt : {', '.join(sorted(unbekannt))}")
        return wert

    def update(self, instance, validated_data):
        neu = validated_data.pop("anlaesse", {})
        instance.mail_anlaesse = {**(instance.mail_anlaesse or {}), **neu}
        return super().update(instance, validated_data)

    def to_representation(self, instance):
        aktiv = anlaesse.stand(instance)
        return {
            **super().to_representation(instance),
            "anlaesse": [
                {"id": k, "modul": modul, "modus": aktiv[k]}
                for k, (modul, _modus, _typ) in anlaesse.ANLAESSE.items()
            ],
            "mails_heute": anlaesse.heute_gesendet(),
        }

    class Meta:
        model = ParametresNotification
        fields = [
            "email_membres",
            "email_cotisations",
            "email_adhesions",
            "email_evenements",
            "email_boutique",
            "email_vote",
            "email_communaute",
            "email_kalender",
            "email_aktivitaet",
            "anlaesse",
            "modifie_par",
            "updated_at",
        ]
        read_only_fields = ["modifie_par", "updated_at"]


class NotificationSerializer(serializers.ModelSerializer):
    """Entièrement en lecture seule côté API — une notification n'est jamais créée ni modifiée
    par un appel client, seulement par `services.notifier` (voir son docstring), à l'exception du
    champ `lu` que `marquer-lue`/`tout-marquer-lu` (views.py) mettent à jour directement en base
    (pas via ce serializer, pour ne pas ouvrir PATCH sur le reste des champs)."""

    class Meta:
        model = Notification
        fields = [
            "id",
            "type_notification",
            "titre",
            "message",
            "lien",
            "lu",
            "created_at",
        ]
        read_only_fields = fields

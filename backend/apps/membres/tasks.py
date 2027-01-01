"""
Tâches Celery — app membres (ajouté le 2026-09-19).

Emails accompagnant un changement AUTOMATIQUE de `Membre.statut`, déclenché par
`apps.membres.services.enregistrer_statut_annuel` (paiement de la cotisation annuelle confirmé ->
actif ; échéance dépassée sans paiement -> inactif — voir `apps.cotisations`). Toujours envoyés
via `.delay()`, jamais en ligne dans `services.py` — même convention que le reste du projet (voir
`apps.boutique.tasks` pour l'incident qui a établi cette règle : un `send_mail()` synchrone dans
un chemin de requête HTTP peut bloquer plusieurs dizaines de secondes si Railway bloque le SMTP
sortant)."""

import logging

from celery import shared_task

from apps.notifications.anlaesse import mail_an
from apps.notifications.email_cid import mail_de_fr
from apps.notifications.services import email_module_actif

from .models import Membre

logger = logging.getLogger(__name__)


def _destinataire_email(membre: Membre) -> str | None:
    user = getattr(membre, "user", None)
    return user.email if user and user.email else None


@shared_task
def envoyer_email_statut_actif(membre_id, annee) -> None:
    try:
        membre = Membre.objects.select_related("user").get(id=membre_id)
    except Membre.DoesNotExist:
        return
    email = _destinataire_email(membre)
    if (
        not email
        or not email_module_actif("membres")
        or not mail_an("mitgliedschaft_aktiv", membre.user)
    ):
        return
    mail_de_fr(
        email,
        (
            "Deine Mitgliedschaft ist wieder aktiv",
            [
                f"Hallo {membre.prenom},",
                f"dein Beitrag {annee} ist als bezahlt eingetragen. Deine Mitgliedschaft "
                f"({membre.numero_membre}) ist wieder aktiv.",
            ],
        ),
        (
            "Votre statut de membre est de nouveau actif",
            [
                f"Bonjour {membre.prenom},",
                f"Votre cotisation {annee} a bien été enregistrée comme payée : votre statut de "
                f"membre ({membre.numero_membre}) est de nouveau actif.",
            ],
        ),
        lien="/mon-adhesion",
    )


@shared_task
def envoyer_email_statut_inactif(membre_id, annee) -> None:
    try:
        membre = Membre.objects.select_related("user").get(id=membre_id)
    except Membre.DoesNotExist:
        return
    email = _destinataire_email(membre)
    if not email or not email_module_actif("membres"):
        return
    mail_de_fr(
        email,
        (
            "Deine Mitgliedschaft ist nicht mehr aktiv",
            [
                f"Hallo {membre.prenom},",
                f"dein Beitrag {annee} wurde nicht rechtzeitig bezahlt. Deine Mitgliedschaft "
                f"({membre.numero_membre}) ist deshalb nicht mehr aktiv. Sobald du in der App "
                "bezahlt hast und der Eingang bestätigt ist, wird sie automatisch wieder aktiv.",
                "Melde dich beim Verein, wenn es bei der Zahlung Schwierigkeiten gibt.",
            ],
        ),
        (
            "Votre statut de membre est passé à inactif",
            [
                f"Bonjour {membre.prenom},",
                f"Votre cotisation {annee} n'a pas été réglée avant l'échéance : votre statut de "
                f"membre ({membre.numero_membre}) est passé à inactif. Il sera réactivé "
                "automatiquement dès que votre paiement dans l'application sera confirmé.",
                "Contactez l'association si vous rencontrez une difficulté pour la régler.",
            ],
        ),
        lien="/mon-adhesion",
    )

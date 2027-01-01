"""
Tâches Celery — app communaute, lot Messagerie privée (CID-SCD-001 §résumé "notification
email si hors ligne").

Déclenchée par `MessagerieConsumer.receive_json` (voir consumers.py) quand un message est
envoyé et que le destinataire n'est PAS connecté au WebSocket de CETTE conversation au
moment de l'envoi (présence suivie via le cache Redis, voir consumers.py — portée par
conversation, pas un statut "en ligne" global).

Comme apps.evenements.tasks (voir son docstring) : l'envoi email est protégé (try/except,
un échec n'empêche jamais la notification in-app) et la notification in-app est créée
indépendamment de l'email. Le contenu du message n'est JAMAIS repris dans l'email/la
notification (CID-SCD-001 — la Messagerie privée est chiffrée précisément pour rester
confidentielle ; un sujet/corps générique évite de recréer une fuite en clair côté email).

`envoyer_notification_message_groupe` (ajoutée le 2026-09-16, lot Groupes de chat) : même
brique de notification in-app mais PAS le même principe de présence — voir sa propre
docstring."""

import logging

from celery import shared_task
from django.utils.html import strip_tags

from apps.membres.models import Membre
from apps.notifications.anlaesse import mail_an
from apps.notifications.email_cid import mail_de_fr
from apps.notifications.models import TypeNotification
from apps.notifications.services import email_module_actif, notifier

from . import services

logger = logging.getLogger(__name__)


@shared_task
def envoyer_notification_message_prive(destinataire_membre_id, expediteur_nom, conversation_id):
    """Email + notification in-app générique (sans contenu) pour un message reçu alors que
    le destinataire n'était pas connecté à la conversation. Retourne True si l'email a été
    envoyé avec succès (la notification in-app est tentée dans tous les cas)."""
    try:
        membre = Membre.objects.select_related("user").get(id=destinataire_membre_id)
    except Membre.DoesNotExist:
        return False

    from .models import ChatEinstellung

    if ChatEinstellung.objects.filter(
        membre=membre, conversation_id=conversation_id, stumm=True
    ).exists():
        return False  # Chat ist stummgeschaltet — weder E-Mail noch Benachrichtigung

    user = membre.user
    lien = f"/chats/direkt/{conversation_id}"
    envoye = False

    if (
        user
        and user.email
        and email_module_actif("communaute")
        and mail_an("private_nachricht", user)
    ):
        try:
            mail_de_fr(
                user.email,
                (
                    "Neue private Nachricht",
                    [f"{expediteur_nom} hat dir eine private Nachricht geschickt."],
                ),
                (
                    "Nouveau message privé",
                    [f"{expediteur_nom} vous a envoyé un nouveau message privé."],
                ),
                lien=lien,
                cta=("Nachricht lesen", "Lire le message"),
                fail_silently=False,
            )
            envoye = True
        except Exception:  # noqa: BLE001 — un échec d'envoi isolé ne doit jamais bloquer
            logger.warning(
                "Échec envoi email message privé à %s (membre %s)",
                user.email,
                destinataire_membre_id,
            )

    if user:
        fr = user.langue_preferee == "fr"
        notifier(
            user,
            TypeNotification.MESSAGE_PRIVE_RECU,
            titre="Nouveau message privé" if fr else "Neue private Nachricht",
            message=(
                f"{expediteur_nom} vous a envoyé un message."
                if fr
                else f"{expediteur_nom} hat dir eine Nachricht geschickt."
            ),
            lien=lien,
        )

    return envoye


@shared_task
def envoyer_notification_message_groupe(groupe_id, auteur_membre_id, text=""):
    """Ajoutée le 2026-09-16 (retour utilisateur : couverture "Messaging und Austausch
    Module") — déclenchée par `GroupeChatConsumer.receive_json` à chaque message envoyé dans un
    groupe de chat. Contrairement à `envoyer_notification_message_prive` ci-dessus, aucun
    contrôle de présence : `GroupeChatConsumer` n'en tient aucun (voir docstring de tête
    consumers.py, "Aucun suivi de présence pour GroupeChatConsumer" — délibérément hors
    périmètre), donc notifie systématiquement tous les autres membres du groupe, même principe
    que `notifications.notifier_nouvelle_reponse_forum` (jamais l'auteur du message
    lui-même). Pas d'email — un chat de groupe est un flux temps réel à fort volume, l'email
    ferait plus de bruit que de service.

    Schalter « Nur bei @Erwähnung » (`ChatEinstellung.nur_erwaehnung`) : ein Mitglied mit diesem
    Schalter wird nur benachrichtigt, wenn `text` seinen Vornamen als @Erwähnung enthält."""
    from . import chats
    from .models import ChatEinstellung, GroupeChat, MembreGroupe

    try:
        groupe = GroupeChat.objects.get(id=groupe_id)
    except GroupeChat.DoesNotExist:
        return 0

    try:
        auteur = Membre.objects.get(id=auteur_membre_id)
    except Membre.DoesNotExist:
        return 0

    lien = f"/chats/gruppe/{groupe_id}"
    titre = f"Nouveau message — {groupe.nom}"
    envoyes = 0
    membres = (
        MembreGroupe.objects.filter(groupe_id=groupe_id)
        .exclude(membre_id=auteur_membre_id)
        .exclude(
            membre_id__in=ChatEinstellung.objects.filter(groupe_id=groupe_id, stumm=True).values(
                "membre_id"
            )
        )
        .select_related("membre__user")
    )
    nur_erwaehnung = set(
        ChatEinstellung.objects.filter(groupe_id=groupe_id, nur_erwaehnung=True).values_list(
            "membre_id", flat=True
        )
    )
    for membre_groupe in membres:
        user = membre_groupe.membre.user
        if not user:
            continue
        if membre_groupe.membre_id in nur_erwaehnung and not chats.erwaehnt(
            text, membre_groupe.membre.prenom
        ):
            continue
        notifier(
            user,
            TypeNotification.COMMUNAUTE_MESSAGE_GROUPE,
            titre=titre,
            message=f"{auteur} a envoyé un message dans {groupe.nom}.",
            lien=lien,
        )
        envoyes += 1

    return envoyes


@shared_task
def synchroniser_donnees_football():
    """Module Fan-Club (2026-09-24) — synchronise `ClassementLigue`, `RencontreCalendrier`,
    `StatistiqueJoueur` et `EquipeInfo` depuis GOAL API (voir services.py pour le détail, et
    l'approche "hybride" documentée dans models.py). Planifiée via Celery Beat, voir
    migrations/0007-0010 pour l'historique des fréquences (dernière en date :
    migrations/0010_migrer_vers_goal_api.py, qui bascule aussi la description de la
    planification). Délègue directement à `services.synchroniser_donnees_football()`
    (standings + fixtures paginés + effectif paginé + fiche équipe — voir docstring de tête
    services.py) — déjà protégée individuellement (aucune levée d'exception attendue ici) ;
    ce wrapper ne fait que journaliser le résultat global."""
    resultat = services.synchroniser_donnees_football()
    logger.info(
        "Synchronisation Fan-Club GOAL API : %s lignes de classement, %s rencontres, "
        "%s statistiques joueurs, équipe-info %s, %s pronostics Tippspiel recalculés.",
        resultat["classement"],
        resultat["calendrier"],
        resultat["statistiques_joueurs"],
        resultat["equipe_info"],
        resultat["tippspiel_points_maj"],
    )
    return resultat


@shared_task
def notifier_publication_importante(publication_id) -> int:
    """Point 8 (2026-10-05) : Neuigkeit marquée "Wichtig" -> notification in-app + email à tous
    les membres actifs (sauf l'auteur). Retourne le nombre d'emails envoyés."""
    from apps.membres.models import StatutMembre

    from .models import Publication

    publication = Publication.objects.select_related("auteur").filter(id=publication_id).first()
    if publication is None or not publication.important or publication.est_masquee:
        return 0

    extrait = " ".join(strip_tags(publication.contenu).split())[:200]
    lien = f"/fil?publication={publication.id}"
    email_actif = email_module_actif("communaute")
    envoyes = 0
    membres = (
        Membre.objects.filter(statut=StatutMembre.ACTIF)
        .exclude(id=publication.auteur_id)
        .select_related("user")
    )
    for membre in membres:
        user = membre.user
        if user is None:
            continue
        notifier(
            user,
            TypeNotification.COMMUNAUTE_PUBLICATION_IMPORTANTE,
            titre="Wichtige Neuigkeit",
            message=extrait,
            lien=lien,
        )
        if email_actif and user.email and mail_an("neuigkeit_wichtig", user):
            try:
                mail_de_fr(
                    user.email,
                    ("Wichtige Neuigkeit", [extrait]),
                    (
                        "Actualité importante",
                        [
                            "Une actualité importante vient d'être publiée. Lisez-la en entier "
                            "dans l'application."
                        ],
                    ),
                    lien=lien,
                    cta=("Ganz lesen", "Lire la suite"),
                    fail_silently=False,
                )
                envoyes += 1
            except Exception:  # noqa: BLE001 — un échec isolé ne bloque jamais la boucle
                logger.warning(
                    "notifier_publication_importante: échec d'envoi user=%s publication=%s",
                    user.id,
                    publication_id,
                )
    return envoyes


@shared_task
def alte_bilder_markieren() -> int:
    """Stündlich : CID-Zeichen in Fotos ohne Zeichen einrechnen (wasserzeichen.py)."""
    from . import wasserzeichen

    return wasserzeichen.alte_bilder_markieren()

"""
Tâches Celery — app vote (RICEFW W-006, Timeline Phase 3) :

  envoyer_notification_ouverture : déclenchée une fois par VoteSessionViewSet.create, à la
    création (= ouverture immédiate, RICEFW W-006) d'une session — email + notification
    in-app à tous les membres éligibles.
  envoyer_notification_resultats : déclenchée à la clôture (manuelle via `cloturer`, ou
    automatique via clore_sessions_expirees ci-dessous) — email + notification in-app
    "résultats disponibles".
  clore_sessions_expirees : planifiée par Celery Beat toutes les minutes (migration
    0002_planifier_cloture_votes) — clôture toute session OUVERTE dont date_fin est
    dépassée, calcule les résultats et les diffuse au groupe WebSocket correspondant.

Même principe de robustesse que apps.evenements.tasks (voir son docstring) : chaque envoi
email individuel est protégé (try/except), la notification in-app est créée indépendamment
du succès de l'email."""

import logging

from asgiref.sync import async_to_sync
from celery import shared_task
from django.utils import timezone

from apps.notifications.anlaesse import mail_an
from apps.notifications.email_cid import mail_de_fr
from apps.notifications.models import TypeNotification
from apps.notifications.services import email_module_actif, notifier

from .models import StatutSession
from .services import calculer_resultats, membres_eligibles_qs

logger = logging.getLogger(__name__)


def _get_session(session_id):
    from .models import VoteSession

    try:
        return VoteSession.objects.get(id=session_id)
    except VoteSession.DoesNotExist:
        return None


def _notifier_eligibles(session, type_notification, de, fr, *, details, meldung) -> int:
    """`de`/`fr` = (Titel, [Absätze]) ; `meldung` = Text der Glocke (DE, FR)."""
    # Corrigé le 2026-09-19 (retour utilisateur : clic sur la notification "Wahlen offen" ne
    # naviguait nulle part) — l'ancien lien "/vote" ne correspondait à aucune route du frontend
    # (la route réelle est "/votes", pluriel, voir App.tsx). Le paramètre ?session= permet en
    # plus à VotePage de rouvrir directement la bonne session (active ou déjà clôturée dans
    # l'historique), voir useDeepLinkCible côté frontend.
    lien = f"/votes?session={session.id}"
    envoyes = 0
    for membre in membres_eligibles_qs(session).select_related("user"):
        user = membre.user
        if not user or not user.email:
            continue
        if email_module_actif("vote") and mail_an("abstimmung", user):
            try:
                mail_de_fr(user.email, de, fr, details=details, lien=lien, fail_silently=False)
                envoyes += 1
            except Exception:  # noqa: BLE001 — un échec d'envoi isolé ne bloque jamais la boucle
                logger.warning(
                    "vote.tasks: échec d'envoi email pour user=%s session=%s", user.id, session.id
                )
        i = 1 if user.langue_preferee == "fr" else 0
        notifier(user, type_notification, titre=(de, fr)[i][0], message=meldung[i], lien=lien)
    return envoyes


@shared_task
def envoyer_notification_ouverture(session_id) -> int:
    session = _get_session(session_id)
    if session is None:
        return 0
    options = [(str(i), o.label) for i, o in enumerate(session.options.all(), start=1)]
    ende = timezone.localtime(session.date_fin)
    de = f"Du kannst bis zum {ende:%d.%m.%Y, %H:%M} Uhr abstimmen."
    fr = f"Vous avez jusqu'au {ende:%d/%m/%Y %H:%M} pour voter."
    beschreibung = [session.description] if session.description else []
    return _notifier_eligibles(
        session,
        TypeNotification.VOTE_OUVERTURE,
        (f"Abstimmung offen: {session.titre}", [de, *beschreibung]),
        (f"Vote ouvert : {session.titre}", [fr]),
        details=(options, options),
        meldung=(de, fr),
    )


@shared_task
def envoyer_notification_resultats(session_id) -> int:
    session = _get_session(session_id)
    if session is None or session.ergebnis_gesperrt:
        return 0
    resultats = calculer_resultats(session)
    stand = (
        f"{resultats['total_participants']}/{resultats['total_eligibles']} "
        f"({resultats['taux_participation']} %)"
    )
    zeilen = resultats["resultats"]
    de = [(r["label"], f"{r['nombre_voix']} Stimmen ({r['pct']} %)") for r in zeilen]
    fr = [(r["label"], f"{r['nombre_voix']} voix ({r['pct']} %)") for r in zeilen]
    return _notifier_eligibles(
        session,
        TypeNotification.VOTE_RESULTATS,
        (f"Ergebnis: {session.titre}", ["Das Ergebnis der Abstimmung steht fest."]),
        (f"Résultats disponibles : {session.titre}", ["Les résultats du vote sont disponibles."]),
        details=([*de, ("Beteiligung", stand)], [*fr, ("Participation", stand)]),
        meldung=(f"Beteiligung: {stand}", f"Participation : {stand}"),
    )


@shared_task
def clore_sessions_expirees() -> int:
    """W-006 (clôture) — Celery Beat, chaque minute (migration
    0002_planifier_cloture_votes). Retourne le nombre de sessions clôturées."""
    from channels.layers import get_channel_layer

    from .models import VoteSession

    maintenant = timezone.now()
    sessions = VoteSession.objects.filter(statut=StatutSession.OUVERTE, date_fin__lte=maintenant)
    channel_layer = get_channel_layer()
    cloturees = 0

    for session in sessions:
        session.statut = StatutSession.CLOTUREE
        session.date_cloture = maintenant
        session.save(update_fields=["statut", "date_cloture"])
        cloturees += 1

        envoyer_notification_resultats.delay(str(session.id))

        if channel_layer is not None and not session.ergebnis_gesperrt:
            async_to_sync(channel_layer.group_send)(
                f"vote_{session.id}",
                {"type": "resultats_disponibles", "payload": calculer_resultats(session)},
            )

    return cloturees

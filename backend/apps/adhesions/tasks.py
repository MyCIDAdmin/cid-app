"""
Tâches Celery — app adhesions (ajouté le 2026-09-16, demande utilisateur : "Baue notification wo
du siehst, dass es Sinn macht").

`envoyer_annonce_campagne` : déclenchée par `CampagneAdhesionViewSet.publier` (views.py), une
seule fois, au moment où la campagne passe de brouillon à publiée — même principe que
`apps.evenements.tasks.envoyer_invitations_evenement` (voir son docstring) : broadcast email +
notification in-app à tous les membres actifs, chaque envoi email individuel protégé
(fail_silently/try-except) pour qu'un échec isolé n'interrompe jamais la boucle, la notification
in-app créée indépendamment de l'email.

`campagne.description` contient du HTML (éditeur « word-like ») : l'email n'affiche que du texte,
donc `strip_tags` avant interpolation.
"""

import logging

from celery import shared_task
from django.utils.html import strip_tags

from apps.membres.models import Membre, StatutMembre
from apps.notifications.anlaesse import mail_an
from apps.notifications.email_cid import mail_de_fr
from apps.notifications.models import TypeNotification
from apps.notifications.services import email_module_actif, notifier

from .models import CampagneAdhesion

logger = logging.getLogger(__name__)


@shared_task
def envoyer_annonce_campagne(campagne_id) -> int:
    """Email + notification in-app à tous les membres actifs, déclenchée à la publication d'une
    campagne d'adhésion. Retourne le nombre d'annonces envoyées avec succès."""
    try:
        campagne = CampagneAdhesion.objects.prefetch_related("offres").get(id=campagne_id)
    except CampagneAdhesion.DoesNotExist:
        return 0

    membres = Membre.objects.filter(statut=StatutMembre.ACTIF).select_related("user")
    lien = "/mon-adhesion"
    envoyes = 0
    offres = [
        (o.nom, f"{o.prix_plein:.2f}".replace(".", ",") + " €")
        for o in campagne.offres.filter(visible=True).order_by("prix_plein")
    ]
    beschreibung = [strip_tags(campagne.description).strip()] if campagne.description else []

    for membre in membres:
        user = membre.user
        if not user or not user.email:
            continue
        if email_module_actif("adhesions") and mail_an("kampagne_neu", user):
            try:
                mail_de_fr(
                    user.email,
                    (
                        f"Neue Mitgliedschaftskampagne: {campagne.nom}",
                        [
                            f"Die Kampagne ist offen, vom {campagne.date_debut:%d.%m.%Y} bis zum "
                            f"{campagne.date_fin:%d.%m.%Y}. Wähle jetzt dein Angebot.",
                            *beschreibung,
                        ],
                    ),
                    (
                        f"Nouvelle campagne d'adhésion : {campagne.nom}",
                        [
                            f"La campagne est ouverte du {campagne.date_debut:%d/%m/%Y} au "
                            f"{campagne.date_fin:%d/%m/%Y}. Choisissez votre offre.",
                        ],
                    ),
                    details=(offres, offres),
                    lien=lien,
                    cta=("Angebote ansehen", "Voir les offres"),
                    fail_silently=False,
                )
                envoyes += 1
            except (
                Exception
            ):  # noqa: BLE001 — un échec d'envoi isolé ne doit jamais bloquer la boucle
                logger.warning(
                    "envoyer_annonce_campagne: échec d'envoi pour user=%s campagne=%s",
                    user.id,
                    campagne_id,
                )
        notifier(
            user,
            TypeNotification.ADHESION_CAMPAGNE_PUBLIEE,
            titre=f"Nouvelle campagne d'adhésion : {campagne.nom}",
            message=f"La campagne {campagne.nom} ({campagne.annee}) est maintenant ouverte.",
            lien=lien,
        )

    return envoyes


@shared_task
def basculer_membres_non_renouveles() -> int:
    """Point 3 (2026-10-06) — quotidien. Pour chaque campagne dont la date limite de
    renouvellement est passée (et pas encore traitée) : tout membre ACTIF ayant une adhésion
    payée dans la campagne précédente mais pas dans celle-ci devient non-membre (INACTIF).
    Passe par enregistrer_statut_annuel -> historique annuel conservé + notification.
    Idempotent : une campagne n'est traitée qu'une fois (bascule_non_renouveles_le)."""
    from django.utils import timezone

    from apps.membres.models import RaisonChangementStatut
    from apps.membres.services import enregistrer_statut_annuel

    from .models import StatutSouscription

    bascules = 0
    a_traiter = CampagneAdhesion.objects.filter(
        date_limite_renouvellement__lte=timezone.localdate(),
        bascule_non_renouveles_le__isnull=True,
    ).order_by("annee")
    for campagne in a_traiter:
        precedente = (
            CampagneAdhesion.objects.filter(annee__lt=campagne.annee)
            .order_by("-annee", "-date_debut")
            .first()
        )
        if precedente is not None:
            renouveles = campagne.souscriptions.filter(statut=StatutSouscription.PAYEE).values_list(
                "membre_id", flat=True
            )
            membres = (
                Membre.objects.filter(
                    statut=StatutMembre.ACTIF,
                    souscriptions__campagne=precedente,
                    souscriptions__statut=StatutSouscription.PAYEE,
                )
                .exclude(id__in=renouveles)
                .distinct()
            )
            for membre in membres:
                enregistrer_statut_annuel(
                    membre,
                    campagne.annee,
                    StatutMembre.INACTIF,
                    RaisonChangementStatut.NON_RENOUVELE,
                )
                bascules += 1
        campagne.bascule_non_renouveles_le = timezone.now()
        campagne.save(update_fields=["bascule_non_renouveles_le"])
    return bascules


@shared_task
def anonymisiere_familiendaten() -> dict:
    """Anonymisiert die Personendaten von Kindern und weiteren Erwachsenen in Familienpaketen,
    sobald die Kampagne länger als `FAMILIE_KINDER_AUFBEWAHRUNG_MONATE` beendet ist (R36, ersetzt
    das Löschen aus Release 34). Historie und Berichte bleiben, der Personenbezug entfällt."""
    from .familie import anonymisiere_familiendaten as lauf

    ergebnis = lauf()
    if ergebnis["kinder"] or ergebnis["erwachsene"]:
        logger.info("Familiendaten anonymisiert: %s", ergebnis)
    return ergebnis


@shared_task
def sende_familien_erinnerungen() -> dict:
    """Erinnert in großen Abständen (höchstens dreimal) an offene Einladungen im Familienpaket
    und an fehlende Ausweisnummern angenommener Erwachsener."""
    from .familie import sende_erinnerungen

    ergebnis = sende_erinnerungen()
    if ergebnis["einladungen"] or ergebnis["profile"] or ergebnis["altershinweise"]:
        logger.info("Familienpaket-Erinnerungen: %s", ergebnis)
    return ergebnis


@shared_task
def sende_nachweis_fehlt(souscription_id: str) -> None:
    """Bestätigt eine Anmeldung mit Rabatt, deren Nachweis noch geprüft werden muss."""
    from . import mails
    from .models import Souscription, StatutSouscription

    s = (
        Souscription.objects.select_related("membre__user", "offre", "campagne")
        .filter(pk=souscription_id, statut=StatutSouscription.EN_ATTENTE_JUSTIFICATIF)
        .first()
    )
    if s is not None:
        mails.nachweis_fehlt(s)

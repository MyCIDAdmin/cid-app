"""
Point d'intégration `apps.notifications` pour ce module (ajouté le 2026-09-16, demande
utilisateur : "Baue notification wo du siehst, dass es Sinn macht") — voir
apps.notifications.services.notifier pour la convention générale et apps.boutique.notifications
pour le même principe (email + in-app dans la même fonction, appelée juste après la transition de
statut concernée).

`envoyer_annonce_campagne` (broadcast à tous les membres actifs) reste dans tasks.py (Celery),
comme apps.evenements — les 3 fonctions ci-dessous notifient un seul membre à la fois, en réaction
directe à une action RH+/membre, donc restent synchrones (pas de tâche Celery à part entière).
"""

from apps.accounts.models import ROLE_LEVELS, Role
from apps.accounts.services import users_role_at_least
from apps.notifications.anlaesse import mail_an
from apps.notifications.email_cid import mail_de_fr
from apps.notifications.models import TypeNotification
from apps.notifications.services import email_module_actif, notifier

LIEN_MON_ADHESION = "/mon-adhesion"
LIEN_ADMIN_JUSTIFICATIFS = "/admin/justificatifs"
STAFF_JUSTIFICATIFS_MIN_LEVEL = ROLE_LEVELS[Role.RH]


def _envoyer_email(user, de, fr, *, details=((), ())) -> None:
    """`de`/`fr` = (Titel, [Absätze])."""
    if not user or not user.email or not email_module_actif("adhesions"):
        return
    mail_de_fr(user.email, de, fr, details=details, lien=LIEN_MON_ADHESION)


def _angaben(souscription, betrag, labels=("Betrag", "Montant")):
    wert = f"{souscription.campagne.nom} — {souscription.offre.nom}"
    euro = f"{betrag:.2f}".replace(".", ",") + " €"
    return [("Angebot", wert), (labels[0], euro)], [("Offre", wert), (labels[1], euro)]


def notifier_nouveau_justificatif_staff(justificatif) -> None:
    """Appelée par `JustificatifRabaisViewSet.create` — uniquement quand c'est le membre
    lui-même qui vient de soumettre son justificatif (jamais quand c'est RH+ qui l'a
    uploadé pour le compte d'un membre, voir views.py : inutile de notifier RH de sa propre
    action, même principe que l'annulation par RH d'une souscription/commande). Diffusée à
    tout RH+ (pas de destinataire unique — c'est une file d'attente partagée, pas un
    justificatif assigné à une personne)."""
    souscription = justificatif.souscription
    membre = souscription.membre
    titre = "Nouveau justificatif à valider"
    message = f"{membre} a soumis un justificatif pour {souscription.campagne.nom}."
    for user in users_role_at_least(STAFF_JUSTIFICATIFS_MIN_LEVEL):
        notifier(
            user,
            TypeNotification.ADHESION_JUSTIFICATIF_SOUMIS,
            titre=titre,
            message=message,
            lien=LIEN_ADMIN_JUSTIFICATIFS,
        )


def notifier_justificatif_valide(justificatif) -> None:
    """Appelée par `JustificatifRabaisViewSet.valider` quand la décision RH+ est "approuve"."""
    souscription = justificatif.souscription
    user = getattr(souscription.membre, "user", None)
    fr = getattr(user, "langue_preferee", "") == "fr"
    _envoyer_email(
        # Die Zahlungsdaten kommen ohnehin in der Auftragsbestätigung.
        user if user and mail_an("nachweis_bestaetigt", user) else None,
        (
            "Nachweis bestätigt",
            [
                "Dein Nachweis für den Rabatt wurde geprüft und bestätigt.",
                "Du kannst den Betrag jetzt bezahlen. Die Zahlungsdaten bekommst du in einer "
                "eigenen E-Mail.",
            ],
        ),
        (
            "Justificatif validé",
            [
                "Votre justificatif de rabais a été vérifié et validé.",
                "Vous pouvez maintenant procéder au paiement. Vous recevrez les informations de "
                "paiement dans un e-mail séparé.",
            ],
        ),
        details=_angaben(
            souscription, souscription.betrag_zu_zahlen, ("Zu zahlen", "Montant à payer")
        ),
    )
    notifier(
        user,
        TypeNotification.ADHESION_JUSTIFICATIF_VALIDE,
        titre="Justificatif validé" if fr else "Nachweis bestätigt",
        message=(
            f"Votre justificatif de rabais pour {souscription.campagne.nom} a été validé."
            if fr
            else f"Dein Nachweis für {souscription.campagne.nom} ist bestätigt. Du kannst jetzt "
            "bezahlen."
        ),
        lien=LIEN_MON_ADHESION,
    )


def notifier_justificatif_refuse(justificatif) -> None:
    """Appelée par `JustificatifRabaisViewSet.valider` quand la décision RH+ est "rejete"."""
    souscription = justificatif.souscription
    user = getattr(souscription.membre, "user", None)
    motif = f"\n\nMotif du refus : {justificatif.motif_rejet}" if justificatif.motif_rejet else ""
    grund = justificatif.motif_rejet
    _envoyer_email(
        user,
        (
            "Nachweis abgelehnt",
            [
                "Dein Nachweis für den Rabatt wurde leider nicht anerkannt.",
                *([f"Grund: {grund}"] if grund else []),
                "Du kannst zum vollen Preis Mitglied werden oder deine Anmeldung zurückziehen.",
            ],
        ),
        (
            "Justificatif refusé",
            [
                "Votre justificatif de rabais n'a pas été accepté.",
                *([f"Motif du refus : {grund}"] if grund else []),
                "Vous pouvez souscrire au prix plein ou annuler votre souscription.",
            ],
        ),
        details=_angaben(
            souscription, souscription.offre.prix_plein, ("Voller Preis", "Prix plein")
        ),
    )
    notifier(
        user,
        TypeNotification.ADHESION_JUSTIFICATIF_REFUSE,
        titre="Justificatif refusé",
        message=(
            f"Votre justificatif de rabais pour {souscription.campagne.nom} a été refusé.{motif}"
        ),
        lien=LIEN_MON_ADHESION,
    )


def notifier_souscription_annulee(souscription) -> None:
    """Appelée par `SouscriptionViewSet.annuler` uniquement quand l'annulation est faite par
    quelqu'un d'autre que le membre propriétaire (RH+/Bureau Admin — "stornieren", demande
    utilisateur du 2026-09-16) : un membre qui annule lui-même sa propre souscription
    ("zurückziehen") n'a pas besoin d'être informé de sa propre action, voir views.py."""
    user = getattr(souscription.membre, "user", None)
    _envoyer_email(
        user,
        ("Anmeldung storniert", ["Deine Anmeldung zur Mitgliedschaft wurde storniert."]),
        ("Souscription annulée", ["Votre souscription a été annulée."]),
        details=_angaben(souscription, souscription.betrag_zu_zahlen),
    )
    notifier(
        user,
        TypeNotification.ADHESION_SOUSCRIPTION_ANNULEE,
        titre="Souscription annulée",
        message=f"Votre souscription à {souscription.campagne.nom} a été annulée.",
        lien=LIEN_MON_ADHESION,
    )

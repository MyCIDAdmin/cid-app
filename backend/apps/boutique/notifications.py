"""Point d'intégration `apps.notifications` pour ce module (Phase 2B) — voir
apps.notifications.services.notifier pour la convention générale et apps.cotisations.notifications
pour le même principe appliqué aux cotisations.

Emails envoyés via Celery (`.delay()`, voir tasks.py) depuis le 2026-09-19, jamais en ligne dans
ces fonctions — corrige une requête HTTP qui pouvait rester bloquée en attente d'une connexion
SMTP (voir docstring de tasks.py pour le détail de l'incident). La notification in-app
(`notifier`, DB seule) reste créée immédiatement, ici, de façon synchrone."""

from django.db import transaction
from django.utils import timezone

from apps.accounts.models import ROLE_LEVELS, Role
from apps.accounts.services import users_role_at_least
from apps.notifications.models import TypeNotification
from apps.notifications.services import notifier

from .models import BonAchat, Commande, StatutCommande
from .tasks import (
    envoyer_email_bon_achat_code,
    envoyer_email_commande_annulee,
    envoyer_email_commande_confirmee,
    envoyer_email_commande_expediee,
    sende_zahlungsbeleg_commande,
)

STAFF_NOUVELLE_COMMANDE_MIN_LEVEL = ROLE_LEVELS[Role.BUREAU_ADMIN]


def _destinataire(commande: Commande):
    return getattr(commande.membre, "user", None)


def notifier_nouvelle_commande_staff(commande: Commande) -> None:
    """Ajoutée le 2026-09-16 (retour utilisateur : couverture "allen Admin Modulen") — appelée
    juste après `notifier_commande_confirmee` par `CommandeViewSet.passer`. Diffusée à tout
    Bureau Admin+ (même niveau que `ORDER_VISIBILITY_MIN_LEVEL`, voir permissions.py), sans
    email (file de gestion partagée, pas de destinataire individuel)."""
    titre = f"Nouvelle commande {commande.numero_commande}"
    message = f"{commande.membre} a passé une commande de {commande.montant_total} €."
    for destinataire in users_role_at_least(STAFF_NOUVELLE_COMMANDE_MIN_LEVEL):
        notifier(
            destinataire,
            TypeNotification.BOUTIQUE_NOUVELLE_COMMANDE,
            titre=titre,
            message=message,
            lien="/admin/boutique",
        )


def notifier_commande_confirmee(commande: Commande) -> None:
    """Appelée juste après la création réussie d'une commande (`CommandeViewSet.passer`)."""
    user = _destinataire(commande)
    envoyer_email_commande_confirmee.delay(str(commande.id))
    notifier(
        user,
        TypeNotification.BOUTIQUE_COMMANDE_CONFIRMEE,
        titre=f"Commande {commande.numero_commande} confirmée",
        message=f"Votre commande d'un montant de {commande.montant_total} € a été enregistrée.",
        # Corrigé le 2026-09-19 (retour utilisateur, clic sur notification sans effet) :
        # "/boutique/commandes" n'existait comme route nulle part côté frontend — ajoutée avec
        # cette même page (voir MesCommandesPage.tsx), ?commande= rouvre directement la
        # commande concernée (même principe que ?evenement=/?publication=/?session= ailleurs).
        # Route mise à jour le 2026-09-23 : "Mes commandes" n'est plus une page séparée mais un
        # onglet de la Boutique (voir BoutiquePage.tsx/?onglet=).
        lien=f"/boutique?onglet=commandes&commande={commande.id}",
    )


def notifier_commande_annulee(commande: Commande, *, selbst: bool = False) -> None:
    """Appelée juste après qu'une commande soit passée à `annulee` (`CommandeViewSet.annuler` ou
    `changer_statut`) ou expirée. L'email part toujours, comme preuve ; la notification in-app
    seulement si ce n'est pas le client lui-même qui vient d'annuler (`selbst`)."""
    user = _destinataire(commande)
    envoyer_email_commande_annulee.delay(str(commande.id))
    if selbst:
        return
    notifier(
        user,
        TypeNotification.BOUTIQUE_COMMANDE_ANNULEE,
        titre=f"Commande {commande.numero_commande} annulée",
        message=f"Votre commande {commande.numero_commande} a été annulée.",
        # voir notifier_commande_confirmee
        lien=f"/boutique?onglet=commandes&commande={commande.id}",
    )


_STATUT_MELDUNG = {
    StatutCommande.EN_PREPARATION: ("wird vorbereitet", "en préparation"),
    StatutCommande.LIVREE: ("wurde zugestellt", "livrée"),
    StatutCommande.REMBOURSEE: ("wurde erstattet", "remboursée"),
}


def notifier_commande_statut(commande: Commande) -> None:
    """Glocke für die übrigen Schritte ; die E-Mail dazu ist abschaltbar (tasks._STATUS_ANLASS)."""
    user = _destinataire(commande)
    texte = _STATUT_MELDUNG.get(commande.statut)
    if user is None or texte is None:
        return
    nr = commande.numero_commande
    fr = user.langue_preferee == "fr"
    notifier(
        user,
        TypeNotification.BOUTIQUE_COMMANDE_EXPEDIEE,
        titre=f"Commande {nr} {texte[1]}" if fr else f"Bestellung {nr} {texte[0]}",
        message="Voir la commande" if fr else "Bestellung ansehen",
        lien=f"/boutique?onglet=commandes&commande={commande.id}",
    )


def notifier_commande_expediee(commande: Commande) -> None:
    """Appelée quand `CommandeViewSet.expedier` fait passer une commande à `expediee` (flux
    normal ou nacherfassement) — voir views.py. Inclut le numéro de suivi/transporteur dans
    l'email quand ils sont renseignés (demande utilisateur du 2026-09-15 : "Versandbestätigung
    per Mail")."""
    user = _destinataire(commande)
    if commande.numero_suivi:
        suivi = (
            f" Numéro de suivi : {commande.numero_suivi}"
            + (f" ({commande.transporteur})" if commande.transporteur else "")
            + "."
        )
    else:
        suivi = ""
    envoyer_email_commande_expediee.delay(str(commande.id))
    notifier(
        user,
        TypeNotification.BOUTIQUE_COMMANDE_EXPEDIEE,
        titre=f"Commande {commande.numero_commande} expédiée",
        message=f"Votre commande vient d'être expédiée.{suivi}",
        # voir notifier_commande_confirmee
        lien=f"/boutique?onglet=commandes&commande={commande.id}",
    )


def notifier_bon_achat_actif(bon: BonAchat) -> None:
    """Appelée juste après la création d'un BonAchat, toujours déjà ACTIF depuis le 2026-09-23
    (voir apps.boutique.views._generer_bons_achat, achat intégré au catalogue — remplace l'ancien
    déclencheur "webhook PSP OU confirmer_paiement manuel d'un BonAchat séparé"), demande
    utilisateur du 2026-09-23 : "Der Code soll in einer schönen Email... geschickt werden".
    Contrairement aux emails de commande (texte brut), celui-ci est HTML (voir
    tasks.envoyer_email_bon_achat_code/emails.py) — seul point de la demande à explicitement
    qualifier l'email d'attendu comme soigné ("schön")."""
    user = getattr(bon.achete_par, "user", None)
    envoyer_email_bon_achat_code.delay(str(bon.id))
    notifier(
        user,
        TypeNotification.BOUTIQUE_BON_ACHAT_ACTIF,
        titre="Votre bon d'achat est prêt",
        message=f"Votre bon d'achat {bon.code} de {bon.montant_initial} € est prêt à l'emploi.",
        # "Mes bons d'achat" n'est plus une page séparée mais un onglet de la Boutique depuis le
        # 2026-09-23 (voir BoutiquePage.tsx/?onglet=), même principe que notifier_commande_*.
        lien=f"/boutique?onglet=bons_achat&bon={bon.id}",
    )


def beleg_nach_zahlung(commande: Commande) -> None:
    """Nach jeder Zahlungsbestätigung einer Bestellung : Rechnung per E-Mail (Ghazi, 2026-12-29).
    Gab es Teilzahlungen, wird der Rest als letzter Teil eingetragen."""
    from apps.cotisations.teilzahlungen import rest_ausgleichen

    rest_ausgleichen(
        "commande",
        commande,
        datum=timezone.localtime(commande.date_paiement_confirme).date(),
        mode=commande.mode_paiement,
    )
    transaction.on_commit(lambda: sende_zahlungsbeleg_commande.delay(str(commande.id)), robust=True)

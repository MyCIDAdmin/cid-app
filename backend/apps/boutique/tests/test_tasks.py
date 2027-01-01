"""Tests tâches Celery envoi d'email — app boutique (ajouté le 2026-09-19, correctif : voir
docstring de apps.boutique.tasks). Même principe que apps.adhesions.tests.test_tasks : le task
est appelé directement (pas via .delay()) et `mailoutbox` (pytest-django) capture les envois
sans jamais toucher un vrai serveur SMTP."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.accounts.models import User
from apps.boutique.models import StatutBonAchat, StatutCommande
from apps.boutique.notifications import notifier_commande_statut
from apps.boutique.tasks import (
    envoyer_email_bon_achat_code,
    envoyer_email_commande_annulee,
    envoyer_email_commande_confirmee,
    envoyer_email_commande_expediee,
    envoyer_email_commande_statut,
)
from apps.boutique.tests.factories import BonAchatFactory, CommandeFactory
from apps.membres.tests.factories import MembreFactory
from apps.notifications.models import Notification, TelegramVerknuepfung
from apps.notifications.telegram import kategorie_von

pytestmark = pytest.mark.django_db


def _membre_avec_compte(email="riadh@example.de"):
    user = User.objects.create_user(email=email, password="Password123!", is_active=True)
    return MembreFactory(user=user)


def test_envoyer_email_commande_confirmee(mailoutbox):
    membre = _membre_avec_compte()
    commande = CommandeFactory(membre=membre, montant_total=Decimal("45.00"))

    envoyer_email_commande_confirmee(str(commande.id))

    assert len(mailoutbox) == 1
    assert commande.numero_commande in mailoutbox[0].subject
    assert mailoutbox[0].to == ["riadh@example.de"]


def test_envoyer_email_commande_confirmee_sans_compte_utilisateur_ne_leve_pas(mailoutbox):
    # Membre sans User lié (FK nullable) — comportement historique : aucun envoi, aucune erreur.
    membre = MembreFactory()
    commande = CommandeFactory(membre=membre)

    envoyer_email_commande_confirmee(str(commande.id))

    assert len(mailoutbox) == 0


def test_envoyer_email_commande_confirmee_commande_introuvable_ne_leve_pas(mailoutbox):
    envoyer_email_commande_confirmee("00000000-0000-0000-0000-000000000000")
    assert len(mailoutbox) == 0


@pytest.mark.parametrize(
    ("felder", "de", "fr"),
    [
        ({}, "überweise nichts mehr", "ne plus rien virer"),
        (
            {"zahlung_bis": timezone.now() - timedelta(days=1)},
            "Zahlungsfrist abgelaufen",
            "délai de paiement est dépassé",
        ),
        ({"date_paiement_confirme": timezone.now()}, "Rückzahlung", "remboursement"),
    ],
)
def test_envoyer_email_commande_annulee(mailoutbox, felder, de, fr):
    commande = CommandeFactory(
        membre=_membre_avec_compte(), statut=StatutCommande.ANNULEE, **felder
    )

    envoyer_email_commande_annulee(str(commande.id))

    assert len(mailoutbox) == 1
    assert "storniert" in mailoutbox[0].subject and "annulée" in mailoutbox[0].subject
    assert de in mailoutbox[0].body and fr in mailoutbox[0].body


def test_envoyer_email_commande_expediee_inclut_le_numero_de_suivi(mailoutbox):
    membre = _membre_avec_compte()
    commande = CommandeFactory(
        membre=membre,
        statut=StatutCommande.EXPEDIEE,
        numero_suivi="DHL123456789",
        transporteur="DHL",
    )

    envoyer_email_commande_expediee(str(commande.id))

    assert len(mailoutbox) == 1
    assert "DHL123456789" in mailoutbox[0].body
    assert "DHL" in mailoutbox[0].body


def test_envoyer_email_commande_expediee_sans_numero_de_suivi(mailoutbox):
    membre = _membre_avec_compte()
    commande = CommandeFactory(membre=membre, statut=StatutCommande.EXPEDIEE)

    envoyer_email_commande_expediee(str(commande.id))

    assert len(mailoutbox) == 1
    assert "Numéro de suivi" not in mailoutbox[0].body


# --- envoyer_email_bon_achat_code (demande utilisateur du 2026-09-23, voir
# apps.boutique.emails) ---


def test_envoyer_email_bon_achat_code(mailoutbox):
    membre = _membre_avec_compte()
    bon = BonAchatFactory(
        achete_par=membre,
        statut=StatutBonAchat.ACTIF,
        montant_initial=Decimal("80.00"),
        solde=Decimal("80.00"),
        date_expiration=timezone.now() + timedelta(days=365 * 3),
    )

    envoyer_email_bon_achat_code(str(bon.id))

    assert len(mailoutbox) == 1
    message = mailoutbox[0]
    assert bon.code in message.subject
    assert message.to == ["riadh@example.de"]
    # Corps texte brut (repli) : code, montant, date d'expiration.
    assert bon.code in message.body
    assert "80,00 €" in message.body
    assert len(message.alternatives) == 1
    corps_html, mimetype = message.alternatives[0]
    assert mimetype == "text/html"
    assert bon.code in corps_html
    assert "80,00 €" in corps_html


def test_envoyer_email_bon_achat_code_echec_envoi_est_journalise_jamais_leve(mailoutbox, caplog):
    # Régression (bug réel constaté en production le 2026-09-23 : email jamais reçu — ni boîte
    # de réception ni spam — sans AUCUNE trace exploitable côté serveur). `fail_silently=True`
    # (ancien comportement) n'aurait de toute façon jamais couvert une exception levée pendant la
    # CONSTRUCTION du message (avant `.send()`) — seul un échec SMTP l'aurait été. Ce test
    # simule les deux cas via un échec de `.send()` (le plus simple à déclencher depuis les
    # tests) et vérifie : (a) aucune exception ne remonte (la tâche Celery ne doit jamais
    # échouer pour un email raté — le bon reste utilisable) et (b) l'échec est bien journalisé
    # (logger.exception), pour rester diagnosticable dans les logs du service celery_worker.
    import logging

    from django.core.mail.backends.locmem import EmailBackend

    membre = _membre_avec_compte()
    bon = BonAchatFactory(achete_par=membre, statut=StatutBonAchat.ACTIF)

    def _send_qui_echoue(self, *args, **kwargs):
        raise Exception("Simulated SMTP failure")

    monkeypatch_cible = EmailBackend.send_messages
    EmailBackend.send_messages = _send_qui_echoue
    # Le handler par défaut de caplog n'est attaché qu'à la racine — config/settings/base.py met
    # `propagate: False` sur le logger "apps" (donc "apps.boutique.tasks" en hérite), ce qui
    # empêche tout enregistrement d'y remonter, même si `logger.exception` a bien été appelé
    # (visible dans le flux stderr capturé par ailleurs). `caplog.at_level(..., logger=...)` ne
    # fait que baisser le niveau du logger visé, il ne le fait PAS remonter à la racine — il
    # faut donc attacher le handler de caplog directement dessus.
    task_logger = logging.getLogger("apps.boutique.tasks")
    task_logger.addHandler(caplog.handler)
    try:
        with caplog.at_level("ERROR", logger="apps.boutique.tasks"):
            envoyer_email_bon_achat_code(str(bon.id))  # ne doit lever aucune exception
    finally:
        EmailBackend.send_messages = monkeypatch_cible
        task_logger.removeHandler(caplog.handler)

    assert len(mailoutbox) == 0
    assert any(bon.code in record.getMessage() for record in caplog.records)


def test_envoyer_email_bon_achat_code_zweisprachig(mailoutbox):
    bon = BonAchatFactory(achete_par=_membre_avec_compte(), statut=StatutBonAchat.ACTIF)

    envoyer_email_bon_achat_code(str(bon.id))

    assert "Gutschein" in mailoutbox[0].subject
    assert "Dein Gutschein ist bereit" in mailoutbox[0].body
    assert "Votre bon d'achat est prêt" in mailoutbox[0].body
    assert mailoutbox[0].attachments == []


def test_envoyer_email_bon_achat_code_sans_compte_utilisateur_ne_leve_pas(mailoutbox):
    # Membre sans User lié (FK nullable) — comportement identique aux emails de commande.
    membre = MembreFactory()
    bon = BonAchatFactory(achete_par=membre, statut=StatutBonAchat.ACTIF)

    envoyer_email_bon_achat_code(str(bon.id))

    assert len(mailoutbox) == 0


def test_envoyer_email_bon_achat_code_bon_introuvable_ne_leve_pas(mailoutbox):
    envoyer_email_bon_achat_code("00000000-0000-0000-0000-000000000000")
    assert len(mailoutbox) == 0


@pytest.mark.parametrize(
    ("statut", "de", "fr"),
    [
        (StatutCommande.EN_PREPARATION, "wird vorbereitet", "en préparation"),
        (StatutCommande.LIVREE, "wurde zugestellt", "livrée"),
        (StatutCommande.REMBOURSEE, "wurde erstattet", "remboursée"),
    ],
)
@pytest.mark.usefixtures("alle_mails")
def test_statusmails(mailoutbox, statut, de, fr):
    commande = CommandeFactory(membre=_membre_avec_compte(), statut=statut)
    envoyer_email_commande_statut(str(commande.id), statut)
    assert de in mailoutbox[0].subject and fr in mailoutbox[0].subject
    # Inzwischen geändert : keine veraltete Mail mehr.
    commande.statut = StatutCommande.ANNULEE
    commande.save()
    envoyer_email_commande_statut(str(commande.id), statut)
    assert len(mailoutbox) == 1


def test_zwischenschritte_mit_telegram_ohne_mail_erstattung_immer(mailoutbox, settings):
    settings.TELEGRAM_BOT_TOKEN = "test"
    membre = _membre_avec_compte()
    TelegramVerknuepfung.objects.create(
        user=membre.user, chat_id=1, kategorien=[kategorie_von("boutique_commande_expediee")]
    )
    for statut in (StatutCommande.EN_PREPARATION, StatutCommande.LIVREE):
        commande = CommandeFactory(membre=membre, statut=statut)
        envoyer_email_commande_statut(str(commande.id), statut)
        notifier_commande_statut(commande)
    assert Notification.objects.filter(destinataire=membre.user).count() == 2
    assert mailoutbox == []
    commande = CommandeFactory(membre=membre, statut=StatutCommande.REMBOURSEE)
    envoyer_email_commande_statut(str(commande.id), StatutCommande.REMBOURSEE)
    assert len(mailoutbox) == 1

"""E-Mails und Glocke zu Teilzahlungen und Zahlungskorrekturen (deutsch und französisch)."""

from django.db import transaction

from apps.notifications.models import TypeNotification
from apps.notifications.services import email_module_actif, notifier

from .models import HinweisQuelle, KorrekturAktion, KorrekturStatus

SEITE = "/admin/zahlungskorrekturen"
_FR_AKTION = {
    KorrekturAktion.ZURUECKSETZEN: "Paiement non reçu (en totalité)",
    KorrekturAktion.ERSTATTET: "Montant remboursé",
    KorrekturAktion.STORNIERT: "Annuler le paiement",
    KorrekturAktion.ANGABEN: "Corriger montant, date ou mode de paiement",
    KorrekturAktion.TEILZAHLUNG: "Retirer un paiement partiel",
}


def _euro(betrag) -> str:
    return f"{betrag:.2f}".replace(".", ",") + " €"


def _mail(email, de, fr, *, lien, details=((), ())) -> None:
    from .tasks import sende_mail_de_fr

    if email and email_module_actif("cotisations"):
        args = [email, list(de), list(fr), lien, [list(details[0]), list(details[1])]]
        transaction.on_commit(lambda: sende_mail_de_fr.delay(*args), robust=True)


def _posten(quelle: str, objekt):
    from .zahlungshinweise import _posten_commande, _posten_cotisation

    if quelle == HinweisQuelle.COTISATION:
        return _posten_cotisation(objekt)
    return _posten_commande(objekt)


def _name(user) -> str:
    membre = getattr(user, "membre", None)
    return f"{membre.prenom} {membre.nom}" if membre else getattr(user, "email", "—")


def teilzahlung_erhalten(quelle: str, objekt, teil, offen) -> None:
    from .auftragsmails import anrede
    from .zahlungshinweise import _adresse

    p = _posten(quelle, objekt)
    _mail(
        _adresse(p.membre),
        (
            "Teilzahlung erhalten",
            [
                anrede("de", p.membre),
                f"wir haben {_euro(teil.betrag)} erhalten. Vielen Dank!",
                f"Offen sind noch {_euro(offen)}. Den Beleg bekommst du, sobald alles bezahlt ist.",
            ],
        ),
        (
            "Paiement partiel reçu",
            [
                anrede("fr", p.membre),
                f"nous avons bien reçu {_euro(teil.betrag)}. Merci !",
                f"Il reste {_euro(offen)} à régler. Vous recevrez le reçu dès que tout sera payé.",
            ],
        ),
        lien=p.link,
        details=(
            [
                ("Wofür", p.bezeichnung),
                ("Erhalten am", f"{teil.datum:%d.%m.%Y}"),
                ("Noch offen", _euro(offen)),
                ("Verwendungszweck", p.referenz),
            ],
            [
                ("Objet", p.bezeichnung),
                ("Reçu le", f"{teil.datum:%d/%m/%Y}"),
                ("Reste à payer", _euro(offen)),
                ("Référence", p.referenz),
            ],
        ),
    )


def korrektur_beantragt(k, empfaenger) -> None:
    von = _name(k.beantragt_von)
    for user in empfaenger:
        notifier(
            user,
            TypeNotification.COTISATION_PAIEMENT_ATTENTE,
            titre="Zahlungskorrektur wartet auf Genehmigung",
            message=f"{von}: {k.bezeichnung}. {k.begruendung}"[:500],
            lien=SEITE,
        )
        _mail(
            user.email,
            (
                "Zahlungskorrektur genehmigen",
                [f"{von} möchte eine bestätigte Zahlung korrigieren. Bitte prüfe den Antrag."],
            ),
            (
                "Correction de paiement à approuver",
                [f"{von} souhaite corriger un paiement confirmé. Merci de vérifier la demande."],
            ),
            lien=SEITE,
            details=(
                [
                    ("Zahlung", k.bezeichnung),
                    ("Korrektur", str(k.get_aktion_display())),
                    ("Begründung", k.begruendung),
                ],
                [
                    ("Paiement", k.bezeichnung),
                    ("Correction", _FR_AKTION[k.aktion]),
                    ("Motif", k.begruendung),
                ],
            ),
        )


def sofort_zurueckgesetzt(k, empfaenger) -> None:
    """Zur Kenntnis : jemand hat die eigene Bestätigung innerhalb von 24 Stunden zurückgenommen."""
    von = _name(k.beantragt_von)
    for user in empfaenger:
        notifier(
            user,
            TypeNotification.COTISATION_PAIEMENT_ATTENTE,
            titre="Zahlung zurückgesetzt",
            message=f"{von}: {k.bezeichnung}. {k.begruendung}"[:500],
            lien=SEITE,
        )
        _mail(
            user.email,
            (
                "Zahlung zurückgesetzt",
                [f"{von} hat die eigene Zahlungsbestätigung zurückgenommen. Du musst nichts tun."],
            ),
            (
                "Paiement remis en attente",
                [f"{von} a annulé sa propre confirmation de paiement. Vous n'avez rien à faire."],
            ),
            lien=SEITE,
            details=(
                [("Zahlung", k.bezeichnung), ("Begründung", k.begruendung)],
                [("Paiement", k.bezeichnung), ("Motif", k.begruendung)],
            ),
        )


def korrektur_entschieden(k) -> None:
    ja = k.status == KorrekturStatus.GENEHMIGT
    notifier(
        k.beantragt_von,
        TypeNotification.COTISATION_PAIEMENT_ATTENTE,
        titre=f"Zahlungskorrektur {'genehmigt' if ja else 'abgelehnt'}",
        message=f"{k.bezeichnung}" + (f": {k.entscheidung_grund}" if k.entscheidung_grund else ""),
        lien=SEITE,
    )


def mitglied_informieren(k, objekt) -> None:
    """Das Mitglied erfährt von der Änderung, aber nicht von der internen Begründung."""
    from .auftragsmails import anrede
    from .teilzahlungen import betrag_von, rest
    from .zahlungshinweise import _adresse

    if k.aktion == KorrekturAktion.ANGABEN:
        return
    p = _posten(k.quelle, objekt)
    if k.aktion in (KorrekturAktion.ZURUECKSETZEN, KorrekturAktion.TEILZAHLUNG):
        offen = rest(k.quelle, objekt)
        de = [
            "wir haben deine Zahlung noch einmal geprüft: Sie ist nicht (vollständig) eingegangen.",
            f"Offen sind {_euro(offen)}. Was von der Zahlung abhängt, ist bis dahin nicht aktiv.",
            "Stimmt das nicht? Dann antworte uns bitte mit dem Zahlungsnachweis.",
        ]
        fr = [
            "nous avons revérifié votre paiement : il n'a pas été reçu (en totalité).",
            f"Il reste {_euro(offen)} à régler. Ce qui dépend du paiement est inactif d'ici là.",
            "Ce n'est pas exact ? Répondez-nous avec le justificatif de paiement.",
        ]
        if k.sofort:
            de[0] = (
                "wir haben deine Zahlung aus Versehen bestätigt. Sie ist noch nicht (vollständig) "
                "eingegangen. Hast du schon einen Beleg bekommen, gilt er nicht."
            )
            fr[0] = (
                "nous avons confirmé votre paiement par erreur. Il n'a pas encore été reçu (en "
                "totalité). Si vous avez déjà reçu un reçu, il n'est pas valable."
            )
        titel = ("Zahlung wieder offen", "Paiement de nouveau ouvert")
        user = getattr(p.membre, "user", None)
        franzoesisch = getattr(user, "langue_preferee", "") == "fr"
        notifier(
            user,
            TypeNotification.ZAHLUNGSHINWEIS,
            titre=titel[1 if franzoesisch else 0],
            message=f"{p.bezeichnung}: {_euro(offen)}",
            lien=p.link,
        )
    elif k.aktion == KorrekturAktion.ERSTATTET:
        de = ["wir haben dir den Betrag erstattet. Was damit bezahlt war, ist beendet."]
        fr = ["nous vous avons remboursé. Ce qui était payé avec ce montant a pris fin."]
        titel = ("Zahlung erstattet", "Paiement remboursé")
    else:
        de = ["deine Zahlung wurde storniert. Was damit bezahlt war, ist beendet."]
        fr = ["votre paiement a été annulé. Ce qui était payé avec ce montant a pris fin."]
        titel = ("Zahlung storniert", "Paiement annulé")
    betrag = _euro(betrag_von(k.quelle, objekt))
    _mail(
        _adresse(p.membre),
        (titel[0], [anrede("de", p.membre), *de]),
        (titel[1], [anrede("fr", p.membre), *fr]),
        lien=p.link,
        details=(
            [("Wofür", p.bezeichnung), ("Betrag", betrag), ("Verwendungszweck", p.referenz)],
            [("Objet", p.bezeichnung), ("Montant", betrag), ("Référence", p.referenz)],
        ),
    )

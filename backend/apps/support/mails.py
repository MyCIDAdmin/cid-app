"""Meldungen des Supports — In-App-Meldung (Sprache des Empfängers) und zweisprachige Mail.

Die Mail nennt nur Ticketnummer und Betreff, nie den Text der Nachricht ; den liest man in der
App. Versandfehler stören die Aktion nicht.
"""

from apps.kalender.benachrichtigung import sprache
from apps.notifications.anlaesse import mail_an
from apps.notifications.email_cid import Texte, envoyer_email_cid
from apps.notifications.models import TypeNotification
from apps.notifications.services import notifier

from . import services

CTA = ("Zum Ticket", "Vers le ticket")


def _sende_mail(user, de, fr, *, lien, details) -> None:
    if not getattr(user, "email", ""):
        return
    details_de, details_fr = details
    textes = {
        "de": Texte(titre=de[0], paragraphes=[de[1]], details=details_de, cta=CTA[0]),
        "fr": Texte(titre=fr[0], paragraphes=[fr[1]], details=details_fr, cta=CTA[1]),
    }
    envoyer_email_cid(
        sujet=f"{de[0]} · {fr[0]}",
        destinataire=user.email,
        textes=textes,
        lien=lien,
        fail_silently=True,
    )


def _melde(user, typ, de, fr, *, lien, details, mail: bool = True) -> None:
    if user is None or not user.is_active:
        return
    titel, text = fr if sprache(user) == "fr" else de
    notifier(user, typ, titre=titel, message=text, lien=lien)
    if mail:
        _sende_mail(user, de, fr, lien=lien, details=details)


def _details(ticket):
    return (
        [("Ticket", f"#{ticket.pk}"), ("Betreff", ticket.betreff)],
        [("Ticket", f"#{ticket.pk}"), ("Objet", ticket.betreff)],
    )


def lien_fuer(ticket) -> str:
    return f"/support?ticket={ticket.pk}"


def buero_neues_ticket(ticket, *, antwort: bool = False) -> None:
    """Neues Ticket (oder neue Antwort der Person) an die zuständige Stelle im Büro."""
    empfaenger = [ticket.bearbeiter] if antwort and ticket.bearbeiter else None
    if empfaenger is None or not empfaenger[0].is_active:
        empfaenger = services.buero_nutzer(ausser=ticket.user_id)
    wer = ticket.name or "—"
    if antwort:
        de = (f"Neue Antwort im Ticket #{ticket.pk}", f"{wer} hat im Ticket geantwortet.")
        fr = (f"Nouvelle réponse au ticket #{ticket.pk}", f"{wer} a répondu au ticket.")
    else:
        de = (f"Neues Support-Ticket #{ticket.pk}", f"{wer} hat ein Ticket eröffnet.")
        fr = (f"Nouveau ticket #{ticket.pk}", f"{wer} a ouvert un ticket.")
    anlass = "ticket_rueckfrage_buero" if antwort else "ticket_neu_buero"
    for nutzer in empfaenger:
        _melde(
            nutzer,
            TypeNotification.SUPPORT_TICKET_NEU,
            de,
            fr,
            lien=lien_fuer(ticket),
            details=_details(ticket),
            mail=mail_an(anlass, nutzer),
        )


# Status in beiden Sprachen und der Satz dazu, wenn das Büro ihn setzt.
STATUS = {
    "offen": (
        ("Offen", "Dein Ticket ist wieder offen. Das Büro kümmert sich darum."),
        ("Ouvert", "Ton ticket est de nouveau ouvert. Le bureau s'en occupe."),
    ),
    "in_bearbeitung": (
        ("In Bearbeitung", "Das Büro bearbeitet jetzt dein Ticket."),
        ("En cours de traitement", "Le bureau traite maintenant ton ticket."),
    ),
    "wartet_auf_antwort": (
        ("Wartet auf Antwort", "Das Büro wartet auf deine Antwort im Ticket."),
        ("En attente de réponse", "Le bureau attend ta réponse dans le ticket."),
    ),
    "geloest": (
        ("Gelöst", "Das Büro hat dein Ticket als gelöst markiert."),
        ("Résolu", "Le bureau a marqué ton ticket comme résolu."),
    ),
    "geschlossen": (
        ("Geschlossen", "Das Büro hat dein Ticket geschlossen."),
        ("Clos", "Le bureau a clos ton ticket."),
    ),
}


def _details_status(ticket):
    de, fr = _details(ticket)
    (status_de, _), (status_fr, _) = STATUS[ticket.status]
    return de + [("Status", status_de)], fr + [("Statut", status_fr)]


def _an_person(ticket, typ, de, fr, *, mail: bool = True) -> None:
    _melde(
        ticket.user,
        typ,
        de,
        fr,
        lien=lien_fuer(ticket),
        details=_details_status(ticket),
        mail=mail,
    )


def person_eroeffnet(ticket) -> None:
    """Eingangsbestätigung für die Person, die das Ticket eröffnet hat."""
    _an_person(
        ticket,
        TypeNotification.SUPPORT_STATUS,
        (
            f"Dein Ticket #{ticket.pk} ist eingegangen",
            "Das Büro kümmert sich darum. Wir benachrichtigen dich bei jedem weiteren Schritt.",
        ),
        (
            f"Ton ticket #{ticket.pk} a bien été reçu",
            "Le bureau s'en occupe. Nous t'informerons à chaque étape.",
        ),
        mail=mail_an("ticket_eingang", ticket.user),
    )


def person_antwort(ticket) -> None:
    _an_person(
        ticket,
        TypeNotification.SUPPORT_ANTWORT,
        (
            f"Antwort auf dein Ticket #{ticket.pk}",
            "Das Büro hat dir geantwortet. Du findest die Antwort im Bereich Support der App.",
        ),
        (
            f"Réponse à ton ticket #{ticket.pk}",
            "Le bureau t'a répondu. Tu trouveras la réponse dans la section Support de "
            "l'application.",
        ),
    )


def person_status(ticket, *, selbst: bool = False) -> None:
    """Jeder Statuswechsel ; `selbst` = die Person hat ihr Ticket selbst geschlossen. „Gelöst“ kommt
    immer auch per E-Mail (z. B. als Antwort auf eine Löschbitte), die Zwischenschritte nur, wenn
    der App-Administrator sie eingeschaltet hat."""
    (status_de, text_de), (status_fr, text_fr) = STATUS[ticket.status]
    if selbst and ticket.status == "geschlossen":
        text_de = "Du hast dein Ticket geschlossen."
        text_fr = "Tu as clos ton ticket."
    _an_person(
        ticket,
        TypeNotification.SUPPORT_STATUS,
        (f"Ticket #{ticket.pk}: {status_de}", text_de),
        (f"Ticket #{ticket.pk} : {status_fr}", text_fr),
        mail=ticket.status == "geloest" or mail_an("ticket_status", ticket.user),
    )

from celery import shared_task
from django.conf import settings

from apps.accounts.services import log_audit_event

from . import alarm, bericht, pflege, review
from .alarm import lauf
from .models import Auffaelligkeit
from .services import bereinigen


@shared_task
def aktivitaet_bereinigen() -> dict:
    """Täglich : Datenpflege anwenden (Fristen des Protokolls und der Hilfsdaten), sofern die
    automatische Pflege eingeschaltet ist."""
    if not pflege.einstellung().automatisch:
        return {"geloescht": 0, "ip_entfernt": 0}
    ergebnis = bereinigen()
    if ergebnis["geloescht"] or ergebnis["ip_entfernt"]:
        log_audit_event("aktivitaet_bereinigt", **ergebnis)
    return ergebnis


@shared_task
def auffaelligkeiten_pruefen() -> dict:
    """Alle 10 Minuten : Auffälligkeitsregeln prüfen und App-Admins bei neuen Funden melden."""
    return lauf()


@shared_task
def monatsbericht_senden() -> dict:
    """Am 1. jedes Monats : Bericht des Vormonats erstellen und an die App-Admins senden."""
    jahr, monat = bericht.vormonat()
    b = bericht.erstellen(jahr, monat)
    log_audit_event("monatsbericht_erstellt", jahr=jahr, monat=monat)
    empfaenger = bericht.senden(b)
    log_audit_event("monatsbericht_gesendet", jahr=jahr, monat=monat, empfaenger=empfaenger)
    return {"jahr": jahr, "monat": monat, "empfaenger": empfaenger}


@shared_task
def rechte_review_anlegen() -> dict:
    """Am 1. jedes Quartals : Rechteprüfung anlegen und die App-Admins informieren."""
    r, neu = review.anlegen()
    if not neu:
        return {"quartal": r.quartal, "neu": False}
    log_audit_event("rechte_review_angelegt", quartal=r.quartal, konten=r.positionen.count())
    return {"quartal": r.quartal, "neu": True, "empfaenger": review.melden(r)}


@shared_task
def sperre_melden(ids: list[str]) -> int:
    """Sofortmeldung an die App-Admins nach einer automatischen Sperre."""
    return alarm.melden(list(Auffaelligkeit.objects.filter(pk__in=ids)))


@shared_task
def sperre_mail_an_person(user_id: str, gesperrt: bool) -> bool:
    """Die betroffene Person erfährt von der Sperre und von der Freigabe (DE und FR)."""
    from apps.accounts.models import User
    from apps.notifications.email_cid import mail_de_fr

    user = User.objects.filter(pk=user_id).first()
    if user is None:
        return False
    kontakt = settings.VEREIN_EMAIL
    if gesperrt:
        return mail_de_fr(
            user.email,
            (
                "Dein Konto wurde vorsorglich gesperrt",
                [
                    "Wir haben ungewöhnlich viele Aktionen über dein Konto bemerkt und es zum "
                    "Schutz gesperrt. Ein Administrator prüft das und schaltet es wieder frei.",
                    f"Warst du das nicht oder hast du Fragen? Schreib uns an {kontakt}.",
                ],
            ),
            (
                "Votre compte a été bloqué par précaution",
                [
                    "Nous avons constaté un nombre inhabituel d'opérations sur votre compte et "
                    "l'avons bloqué par sécurité. Un administrateur vérifie et le débloquera.",
                    f"Ce n'était pas vous ou vous avez une question ? Écrivez-nous à {kontakt}.",
                ],
            ),
        )
    return mail_de_fr(
        user.email,
        (
            "Dein Konto ist wieder frei",
            [
                "Wir haben dein Konto geprüft und wieder freigeschaltet. Du kannst dich jetzt "
                "anmelden.",
                "Kamen die Aktionen nicht von dir, ändere bitte dein Passwort.",
            ],
        ),
        (
            "Votre compte est débloqué",
            [
                "Nous avons vérifié votre compte et l'avons débloqué. Vous pouvez vous connecter.",
                "Si ces opérations ne venaient pas de vous, changez votre mot de passe.",
            ],
        ),
        lien="/login",
        cta=("Zur Anmeldung", "Se connecter"),
    )

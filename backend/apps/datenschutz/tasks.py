from celery import shared_task

from apps.accounts.services import log_audit_event
from apps.notifications.email_cid import mail_de_fr


@shared_task
def archive_loeschen() -> int:
    """Täglich : Namen und Anschriften nach Ablauf der Aufbewahrungsfrist löschen."""
    from . import anonymisierung

    n = anonymisierung.archive_loeschen()
    if n:
        log_audit_event("datenschutz_archiv_geloescht", anzahl=n)
    return n


@shared_task
def fristen_anwenden() -> dict:
    """Täglich : Daten nach Ablauf ihrer Frist entfernen (fristen.py)."""
    from . import fristen

    ergebnis = fristen.anwenden()
    if any(ergebnis.values()):
        log_audit_event("datenschutz_fristen", **ergebnis)
    return ergebnis


@shared_task
def abschluss_mail(email: str, mit_archiv: bool) -> bool:
    """Letzte E-Mail an die bisherige Adresse (Art. 12 Abs. 3 DSGVO : Mitteilung der Maßnahme)."""
    de = [
        "wir haben dein Konto geschlossen und deine persönlichen Daten in der CID-App entfernt.",
        "Vereinszahlen und die Historie bleiben ohne Bezug zu deiner Person erhalten.",
    ]
    fr = [
        "nous avons fermé votre compte et supprimé vos données personnelles de l'application CID.",
        "Les chiffres et l'historique de l'association sont conservés sans lien avec vous.",
    ]
    if mit_archiv:
        de.append(
            "Name und Anschrift zu deinen Zahlungen müssen wir wegen gesetzlicher Fristen noch "
            "aufbewahren. Sie sind gesperrt und werden danach automatisch gelöscht."
        )
        fr.append(
            "Nous devons encore conserver le nom et l'adresse liés à vos paiements en raison de "
            "délais légaux. Ces données sont bloquées, puis supprimées automatiquement."
        )
    return mail_de_fr(
        email, ("Deine Daten wurden entfernt", de), ("Vos données ont été supprimées", fr)
    )

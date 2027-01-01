"""Wann eine Nachricht zusätzlich per E-Mail kommt — je Anlass, vom App-Administrator einstellbar.

  immer       E-Mail an alle Betroffenen
  ohne_push   E-Mail nur an Personen, die die Meldung weder per Push noch per Telegram bekommen
  app         nur die Meldung in der App (mit Push und Telegram, wo eingerichtet)

Die Voreinstellungen hat Ghazi am 02.01.2027 Bereich für Bereich festgelegt (Tagesgrenze des
Mailanbieters). Nicht umschaltbar, weil sie Belege, Fristen oder Sicherheit betreffen :
Anmeldecodes, Auftragsbestätigungen, Belege, Zahlungserinnerungen, Teilzahlungen und
Korrekturen, Stornierungen, Erstattungen, Eintrittstickets, Antworten und „Gelöst“ im Ticket,
Ablehnungen, Sitzungsprotokolle, offizielle Bekanntmachungen zu Wahlen, Sicherheitsalarme,
Tresor und Datenschutz.
"""

import logging
from datetime import timedelta

from django.core.cache import cache
from django.utils import timezone

from .models import ParametresNotification
from .models import TypeNotification as T

logger = logging.getLogger(__name__)

IMMER, OHNE_PUSH, APP = MODI = ("immer", "ohne_push", "app")

# Kennung → (Modul für die Anzeige, Voreinstellung, Art der Meldung in der App)
ANLAESSE = {
    "bestellung_vorbereitung": ("boutique", OHNE_PUSH, T.BOUTIQUE_COMMANDE_EXPEDIEE),
    "bestellung_versendet": ("boutique", IMMER, T.BOUTIQUE_COMMANDE_EXPEDIEE),
    "bestellung_zugestellt": ("boutique", OHNE_PUSH, T.BOUTIQUE_COMMANDE_EXPEDIEE),
    "ticket_eingang": ("support", OHNE_PUSH, T.SUPPORT_STATUS),
    "ticket_status": ("support", OHNE_PUSH, T.SUPPORT_STATUS),
    "ticket_neu_buero": ("support", IMMER, T.SUPPORT_TICKET_NEU),
    "ticket_rueckfrage_buero": ("support", OHNE_PUSH, T.SUPPORT_TICKET_NEU),
    "private_nachricht": ("communaute", OHNE_PUSH, T.MESSAGE_PRIVE_RECU),
    "forum_antwort": ("communaute", OHNE_PUSH, T.COMMUNAUTE_REPONSE_FORUM),
    "neuigkeit_wichtig": ("communaute", IMMER, T.COMMUNAUTE_PUBLICATION_IMPORTANTE),
    "treffen_anmeldung": ("regionen", OHNE_PUSH, T.REGION_VERANSTALTUNG),
    "treffen_erinnerung": ("regionen", IMMER, T.REGION_VERANSTALTUNG),
    "treffen_absage": ("regionen", IMMER, T.REGION_VERANSTALTUNG),
    "treffen_pruefung": ("regionen", IMMER, T.REGION_VERANSTALTUNG),
    "mitgliedschaft_aktiv": ("membres", IMMER, T.MEMBRE_STATUT_ACTIF),
    "geburtstag": ("membres", IMMER, T.BIENVENUE),
    "nachweis_bestaetigt": ("adhesions", IMMER, T.ADHESION_JUSTIFICATIF_VALIDE),
    "familie_antwort": ("adhesions", IMMER, T.FAMILIE_ANTWORT),
    "kampagne_neu": ("adhesions", IMMER, T.ADHESION_CAMPAGNE_PUBLIEE),
    "veranstaltung_einladung": ("evenements", OHNE_PUSH, T.EVENEMENT_INVITATION),
    "veranstaltung_erinnerung": ("evenements", OHNE_PUSH, T.EVENEMENT_RAPPEL),
    "veranstaltung_warteliste": ("evenements", IMMER, T.EVENEMENT_RAPPEL),
    "veranstaltung_absage": ("evenements", IMMER, T.EVENEMENT_ANNULE),
    "abstimmung": ("vote", OHNE_PUSH, T.VOTE_OUVERTURE),
    "kalender_aenderung": ("kalender", IMMER, T.KALENDER_AENDERUNG),
    "kalender_umfrage": ("kalender", IMMER, T.KALENDER_UMFRAGE),
    "beitragsaktion": ("cotisations", OHNE_PUSH, T.AKTION_FRIST),
    "hilfe_entscheidung": ("projets", IMMER, T.PROJEKT_BEWERBUNG_ENTSCHIEDEN),
    "organigramm": ("verein", OHNE_PUSH, T.ORGANIGRAMM),
    "admin_berichte": ("aktivitaet", OHNE_PUSH, T.AKTIVITAET_BERICHT),
}


def stand(parametres) -> dict[str, str]:
    eigene = parametres.mail_anlaesse or {}
    return {k: eigene.get(k, modus) for k, (_modul, modus, _typ) in ANLAESSE.items()}


def mail_an(anlass: str, user) -> bool:
    """Soll diese Person zu diesem Anlass eine E-Mail bekommen ?"""
    modus = stand(ParametresNotification.get_solo())[anlass]
    if modus == OHNE_PUSH:
        return not hat_push_oder_telegram(user, ANLAESSE[anlass][2])
    return modus == IMMER


def hat_push_oder_telegram(user, typ: str) -> bool:
    """Kommt eine Meldung dieser Art wirklich an ? Gerät oder Chat reicht nicht : die Person kann
    die Art in ihrem Profil abgewählt haben, dann soll sie die E-Mail bekommen."""
    from .services import push_aktiv, telegram_aktiv

    return user is not None and (push_aktiv(user, typ) or telegram_aktiv(user, typ))


# --- Zähler der heute versendeten E-Mails (nur die Anzahl, für die Verwaltung) ---


def _schluessel() -> str:
    return f"mails-gesendet:{timezone.localdate()}"


def zaehlen(anzahl: int = 1) -> None:
    try:
        cache.add(_schluessel(), 0, timeout=int(timedelta(days=2).total_seconds()))
        cache.incr(_schluessel(), anzahl)
    except Exception:  # der Zähler darf den Versand nie stören
        logger.warning("Mailzähler nicht erreichbar", exc_info=True)


def heute_gesendet() -> int | None:
    try:
        return cache.get(_schluessel(), 0)
    except Exception:
        return None

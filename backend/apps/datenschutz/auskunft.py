"""Auskunft und Datenübertragung (Art. 15 und 20 DSGVO) : alles, was die App über eine Person
speichert, als ZIP mit einer lesbaren Seite (HTML) und einer maschinenlesbaren Datei (JSON).

Aufgenommen werden Zeilen, in denen die Person betroffen oder Verfasser ist. Nicht enthalten :
Zeilen, die sie nur in einer Funktion für andere bearbeitet hat (dort geht es um andere), geheime
Werte (Passwort, Codes, Schlüssel) und interne Notizen. tests/test_fristen_auskunft.py prüft, dass
jede Beziehung zu Konto oder Mitglied eingeordnet ist.
"""

import io
import json
import zipfile
from html import escape

from django.apps import apps
from django.db import models
from django.utils import timezone

from apps.accounts.models import User
from apps.membres.models import Membre

# Modell → Suchpfade. `membre`/`user` werden durch die Person ersetzt.
QUELLEN = {
    "accounts.AuditLogEntry": ["user"],
    "accounts.DeviceSession": ["user"],
    "accounts.Passkey": ["user"],
    "adhesions.FamilienErwachsener": ["membre", "souscription__membre"],
    "adhesions.FamilienKind": ["souscription__membre"],
    "adhesions.JustificatifRabais": ["souscription__membre"],
    "adhesions.Mitgliedskarte": ["membre"],
    "adhesions.MitgliedschaftsAntrag": ["souscription__membre"],
    "adhesions.Souscription": ["membre"],
    "aktivitaet.Nutzung": ["user"],
    "aktivitaet.Sperre": ["user"],
    "boutique.BonAchat": ["achete_par"],
    "boutique.Commande": ["membre"],
    "boutique.LigneCommande": ["commande__membre"],
    "boutique.PanierReservierung": ["membre"],
    "boutique.Reservierung": ["membre"],
    "communaute.ChatEinstellung": ["membre"],
    "communaute.ChatReaktion": ["membre"],
    "communaute.Commentaire": ["auteur"],
    "communaute.MatchCommentaire": ["auteur"],
    "communaute.MatchReaction": ["membre"],
    "communaute.MembreGroupe": ["membre"],
    "communaute.MessageGroupe": ["auteur"],
    "communaute.MessageGroupeLike": ["membre"],
    "communaute.MessagePrive": ["expediteur"],
    "communaute.MessagePriveLike": ["membre"],
    "communaute.ParticipationQuiz": ["membre"],
    "communaute.Photo": ["membre"],
    "communaute.PhotoCommentaire": ["auteur"],
    "communaute.PhotoLike": ["membre"],
    "communaute.Publication": ["auteur"],
    "communaute.PublicationLike": ["membre"],
    "communaute.PublicationPartage": ["membre"],
    "communaute.Reaktion": ["membre"],
    "communaute.ReponseForum": ["auteur"],
    "communaute.SpielerStimme": ["membre"],
    "communaute.Sujet": ["auteur"],
    "communaute.TippspielTeilnahme": ["membre"],
    "communaute.TippspielTip": ["teilnahme__membre"],
    "communaute.UmfrageStimme": ["membre"],
    "cotisations.AktionsErinnerung": ["membre"],
    "cotisations.Cotisation": ["membre"],
    "cotisations.RelanceCotisation": ["membre"],
    "cotisations.Zahlungseingang": ["membre"],
    "cotisations.Zahlungshinweis": ["membre"],
    "cotisations.Zahlungskorrektur": ["membre"],
    "datenschutz.Loeschvorgang": ["user", "membre"],
    "eintritt.EinlassHelfer": ["user"],
    "eintritt.Eintrittsticket": ["inscription__membre", "teilnahme__user"],
    "evenements.Covoiturage": ["conducteur"],
    "evenements.Inscription": ["membre"],
    "evenements.ReservationCovoiturage": ["membre"],
    "kalender.DienstEintragung": ["user"],
    "kalender.TerminEinladung": ["user"],
    "kalender.Terminstimme": ["user"],
    "membres.HistoriqueStatutMembre": ["membre"],
    "membres.MembreFaehigkeit": ["membre"],
    "notifications.Geburtstagsgruss": ["user"],
    "notifications.Notification": ["destinataire"],
    "notifications.PushAbo": ["user"],
    "notifications.PushEinstellung": ["user"],
    "notifications.TelegramVerknuepfung": ["user"],
    "projets.Aufgabe": ["verantwortlich"],
    "projets.AufgabeKommentar": ["autor"],
    "projets.HilfeAngebot": ["membre"],
    "projets.ProjetBewerbung": ["membre"],
    "projets.ProjetMitglied": ["membre"],
    "rbac.UserRoleAssignment": ["user"],
    "regionen.Beitrag": ["autor"],
    "regionen.FanProfil": ["user"],
    "regionen.Reaktion": ["user"],
    "regionen.Teilnahme": ["user"],
    "regionen.Verantwortlicher": ["user"],
    "reisen.ChecklistePunkt": ["besitzer"],
    "reisen.ChecklisteErledigt": ["user"],
    "reisen.Aufgabe": ["verantwortlich"],
    "reisen.KostenAnteil": ["user"],
    "reisen.Kostenposten": ["bezahlt_von"],
    "reisen.ReiseErinnerung": ["user"],
    "reisen.ReiseInfoGelesen": ["user"],
    "reisen.ReiseTeilnehmer": ["user"],
    "reisen.Stimme": ["user"],
    "support.Ticket": ["user"],
    "support.TicketNachricht": ["ticket__user"],
    "tresor.TresorLesung": ["user"],
    "tresor.TresorZugang": ["user"],
    "umfragen.UmfrageEinreichung": ["user"],
    "umfragen.UmfrageTeilnahme": ["user"],
    "verein.OrgaPerson": ["membre"],
    "vote.ParticipationVote": ["membre"],
    "wahlen.AusschussMitglied": ["membre"],
    "wahlen.Einspruch": ["einreicher"],
    "wahlen.KandidatPerson": ["membre"],
    "wahlen.Kandidatur": ["einreicher"],
    "wahlen.ReglementGelesen": ["membre"],
    "wahlen.Unterstuetzung": ["membre"],
}
BEREICHE = {
    "accounts": "Konto und Anmeldung / Compte et connexion",
    "adhesions": "Mitgliedschaft / Adhésion",
    "aktivitaet": "Nutzung und Sicherheit / Utilisation et sécurité",
    "boutique": "Shop / Boutique",
    "communaute": "Gemeinschaft und Chats / Communauté et discussions",
    "cotisations": "Zahlungen / Paiements",
    "datenschutz": "Datenschutz / Protection des données",
    "eintritt": "Eintrittstickets / Billets",
    "evenements": "Veranstaltungen und Fahrten / Événements et trajets",
    "kalender": "Kalender / Calendrier",
    "membres": "Mitgliedskarte / Fiche membre",
    "notifications": "Benachrichtigungen / Notifications",
    "projets": "Projekte / Projets",
    "rbac": "Rollen / Rôles",
    "regionen": "Sektoren / Secteurs",
    "reisen": "Reisen / Voyages",
    "support": "Hilfe und Support / Aide et support",
    "tresor": "Tresor / Coffre",
    "umfragen": "Umfragen / Sondages",
    "verein": "Organigramm / Organigramme",
    "vote": "Abstimmungen / Votes",
    "wahlen": "Wahlen / Élections",
}
# Geheimes und Internes. Felder mit diesen Wortteilen fehlen in jedem Modell.
GEHEIM = (
    "password",
    "token",
    "secret",
    "hash",
    "schluessel",
    "public_key",
    "credential",
    "p256dh",
    "auth",
    "archiv",
    "notes_securite",
    "fingerprint",
    "sel",
    "nummernstand",
    "metadata",
)
GEHEIM_AUSNAHMEN = {"selbst_beantragt", "selbst"}
# Verweise, deren Bezeichnung hilft und keine andere Person nennt.
BENENNBAR = {
    "evenements.Evenement",
    "regionen.Veranstaltung",
    "adhesions.OffreAdhesion",
    "adhesions.CampagneAdhesion",
    "cotisations.ArticleCatalogue",
    "boutique.Produit",
    "projets.Projet",
    "communaute.Album",
    "communaute.GroupeChat",
    "umfragen.Umfrage",
    "membres.Faehigkeit",
    "rbac.RoleDefinition",
    "wahlen.Wahl",
    "vote.VoteSession",
}


def _geheim(name: str) -> bool:
    return name not in GEHEIM_AUSNAHMEN and any(
        name == g or name.startswith(f"{g}_") or name.endswith(f"_{g}") or name == f"{g}s"
        for g in GEHEIM
    )


def _wert(obj, feld):
    if isinstance(feld, models.ForeignKey):
        if feld.related_model._meta.label not in BENENNBAR:
            return None
        ziel = getattr(obj, feld.name)
        return str(ziel) if ziel is not None else None
    wert = feld.value_from_object(obj)
    if wert in (None, "", [], {}):
        return None
    if isinstance(feld, models.FileField):
        return str(wert)
    if feld.choices:
        return str(getattr(obj, f"get_{feld.name}_display")())
    if isinstance(wert, (dict, list, bool, int)):
        return wert
    if hasattr(wert, "isoformat"):
        return wert.isoformat()
    return str(wert)


def _zeile(obj) -> dict:
    zeile = {}
    for feld in obj._meta.concrete_fields:
        if _geheim(feld.name) or feld.primary_key:
            continue
        wert = _wert(obj, feld)
        if wert is not None:
            zeile[feld.name] = wert
    return zeile


def sammeln(membre: Membre | None, user: User | None) -> dict:
    """{Bereich: [Zeilen]} ; Bereiche ohne Daten fehlen."""
    daten = {}
    if user is not None:
        daten["Konto / Compte"] = [_zeile(user)]
    if membre is not None:
        daten["Mitglied / Membre"] = [_zeile(membre)]
    for label, pfade in QUELLEN.items():
        modell = apps.get_model(label)
        bedingung = models.Q()
        for pfad in pfade:
            ziel = modell
            for teil in pfad.split("__"):
                ziel = ziel._meta.get_field(teil).related_model
            person = user if ziel is User else membre
            if person is not None:
                bedingung |= models.Q(**{pfad: person})
        if not bedingung:
            continue
        zeilen = modell.objects.filter(bedingung)
        if label == "support.TicketNachricht":
            zeilen = zeilen.filter(intern=False)
        liste = [_zeile(z) for z in zeilen.distinct()]
        if liste:
            bereich = BEREICHE[modell._meta.app_label]
            daten.setdefault(bereich, []).extend({"_art": label, **z} for z in liste)
    return daten


def _html(daten: dict, name: str, stand: str) -> str:
    teile = [
        "<!doctype html><html lang=de><meta charset=utf-8><meta name=viewport "
        "content='width=device-width'><title>MyCID</title><style>body{font:15px/1.5 sans-serif;"
        "max-width:60rem;margin:2rem auto;padding:0 1rem}h2{color:#b00020;margin-top:2rem}"
        "dl{display:grid;grid-template-columns:minmax(9rem,16rem) 1fr;gap:.2rem 1rem;"
        "border-top:1px solid #ddd;padding:.6rem 0;margin:0}dt{color:#666}"
        "dd{margin:0;overflow-wrap:anywhere}</style>",
        f"<h1>Deine Daten in MyCID / Vos données dans MyCID</h1><p>{escape(name)} · {stand}</p>",
        "<p>Zwecke, Rechtsgrundlagen, Empfänger und Speicherfristen stehen in der "
        "Datenschutzerklärung der App. / Les finalités, bases légales, destinataires et durées de "
        "conservation figurent dans la déclaration de confidentialité de l'application.</p>",
    ]
    for bereich, zeilen in daten.items():
        teile.append(f"<h2>{escape(bereich)} ({len(zeilen)})</h2>")
        for z in zeilen:
            felder = "".join(
                f"<dt>{escape(k.lstrip('_'))}</dt><dd>{escape(str(v))}</dd>" for k, v in z.items()
            )
            teile.append(f"<dl>{felder}</dl>")
    return "".join(teile)


def als_zip(membre: Membre | None, user: User | None) -> bytes:
    from .anonymisierung import _name

    stand = timezone.localtime()
    daten = sammeln(membre, user)
    puffer = io.BytesIO()
    with zipfile.ZipFile(puffer, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("meine-daten.html", _html(daten, _name(membre, user), f"{stand:%d.%m.%Y %H:%M}"))
        z.writestr(
            "meine-daten.json",
            json.dumps(
                {"stand": stand.isoformat(), "daten": daten},
                ensure_ascii=False,
                indent=2,
                default=str,
            ),
        )
        if membre is not None and membre.photo:
            try:
                with membre.photo.open("rb") as f:
                    z.writestr("profilbild." + membre.photo.name.rsplit(".", 1)[-1], f.read())
            except (
                Exception
            ):  # noqa: BLE001 — ohne Bild ist die Auskunft trotzdem vollständig lesbar
                z.writestr("profilbild-nicht-lesbar.txt", membre.photo.name)
    return puffer.getvalue()

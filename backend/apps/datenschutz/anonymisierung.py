"""Eine Person anonymisieren, ohne Zahlen, Zahlungen und Historie zu verlieren.

Grundsatz : Zeilen mit Bedeutung für Berichte (Zahlungen, Mitgliedschaften, Anmeldungen,
Bestellungen, Abstimmungen) bleiben und hängen weiter an derselben Fiche ; die Fiche selbst
verliert alles, was auf die Person hinweist. Rein persönliche Daten (Geräte, Hinweise, Ausweise,
Fähigkeiten …) werden gelöscht, private Texte geleert. Öffentliche Beiträge bleiben ohne Namen.

Neue Modelle mit Bezug zu `User` oder `Membre` müssen hier eingeordnet werden ;
tests/test_vollstaendig.py schlägt sonst fehl.
"""

import json
import logging
import secrets
from datetime import date

from django.apps import apps
from django.conf import settings
from django.db import models, transaction
from django.db.models import Max, Q, TextField
from django.db.models.functions import Cast
from django.utils import timezone

from apps.accounts.models import AuditLogEntry, Role, User
from apps.membres.models import Membre, Sexe, StatutMembre

from .models import Loeschvorgang

logger = logging.getLogger("apps.datenschutz")

VORNAME, NACHNAME = "Ehemaliges", "Mitglied"
NAME = f"{VORNAME} {NACHNAME}"
ENTFERNT = "[entfernt]"
MAIL_DOMAIN = "geloescht.invalid"  # RFC 2606 : wird nie zugestellt, siehe email_cid


class NichtMoeglich(Exception):
    """Es gibt Gründe, die zuerst geklärt werden müssen (`gruende`)."""

    def __init__(self, gruende):
        super().__init__(", ".join(gruende))
        self.gruende = gruende


def ist_anonym(membre=None, user=None) -> bool:
    mail = (user.email if user else "") or (membre.email if membre else "")
    return mail.endswith("@" + MAIL_DOMAIN)


# --- Prüfen -----------------------------------------------------------------------------------


def _m(label):
    return apps.get_model(label)


def hindernisse(membre, user, *, durch=None) -> list[str]:
    """Muss vorher erledigt werden, sonst gehen Vorgänge verloren."""
    gruende = []
    if ist_anonym(membre, user):
        gruende.append("schon_anonym")
    if user is not None:
        if durch is not None and user.pk == durch.pk:
            gruende.append("eigenes_konto")
        if user.role == Role.SUPER_ADMIN or user.is_superuser:
            gruende.append("app_admin")
    if membre is not None:
        if _m("cotisations.Cotisation").objects.filter(membre=membre, statut="en_attente").exists():
            gruende.append("offene_zahlung")
        if (
            _m("boutique.Commande")
            .objects.filter(membre=membre)
            .exclude(statut__in=["livree", "annulee", "remboursee"])
            .exists()
        ):
            gruende.append("offene_bestellung")
    return gruende


def hinweise(membre, user) -> list[dict]:
    """Sollte die Person wissen, die entscheidet ; verhindert nichts."""
    heute = timezone.localdate()
    liste = []

    def nenne(code, n):
        if n:
            liste.append({"code": code, "anzahl": n})

    if membre is not None:
        nenne(
            "aktive_mitgliedschaft",
            _m("adhesions.Souscription")
            .objects.filter(membre=membre, statut="payee", campagne__date_fin__gte=heute)
            .count(),
        )
        nenne(
            "familie",
            _m("adhesions.FamilienKind")
            .objects.filter(souscription__membre=membre, anonymisiert_am__isnull=True)
            .count()
            + _m("adhesions.FamilienErwachsener")
            .objects.filter(souscription__membre=membre, anonymisiert_am__isnull=True)
            .count(),
        )
        nenne(
            "kommende_anmeldungen",
            _m("evenements.Inscription")
            .objects.filter(membre=membre, evenement__date_evenement__gte=heute)
            .count()
            + _m("evenements.Covoiturage")
            .objects.filter(conducteur=membre, date_trajet__gte=heute)
            .count(),
        )
        nenne(
            "kandidatur",
            _m("wahlen.KandidatPerson")
            .objects.filter(membre=membre)
            .exclude(kandidatur__wahl__status="abgeschlossen")
            .count(),
        )
        nenne("fotos", _m("communaute.Photo").objects.filter(membre=membre).count())
        nenne(
            "beitraege",
            sum(
                _m(label).objects.filter(auteur=membre).count()
                for label in (
                    "communaute.Publication",
                    "communaute.Commentaire",
                    "communaute.Sujet",
                    "communaute.ReponseForum",
                )
            ),
        )
        nenne("gutscheine", _m("boutique.BonAchat").objects.filter(achete_par=membre).count())
    if user is not None:
        nenne("rollen", _rollen(user).count())
        nenne("sektor", _m("regionen.Verantwortlicher").objects.filter(user=user).count())
    return liste


def _rollen(user):
    return _m("rbac.UserRoleAssignment").objects.filter(user=user).exclude(role__slug=Role.MEMBRE)


# --- Archiv für Zahlungen ---------------------------------------------------------------------


def _archiv(membre) -> tuple[str, date | None]:
    """(JSON, aufbewahren bis) — leer, wenn es keine Zahlung gibt. Enthält nur, was ein Beleg
    nennt : Name, Anschrift, Lieferangaben und den Verwendungszweck von Eingängen."""
    if membre is None:
        return "", None
    zahlungen = _m("cotisations.Cotisation").objects.filter(
        membre=membre, statut__in=["payee", "remboursee"]
    )
    bestellungen = _m("boutique.Commande").objects.filter(
        membre=membre, date_paiement_confirme__isnull=False
    )
    eingaenge = _m("cotisations.Zahlungseingang").objects.filter(membre=membre)
    gutscheine = _m("boutique.BonAchat").objects.filter(
        achete_par=membre, date_paiement_confirme__isnull=False
    )
    tipps = _m("communaute.TippspielTeilnahme").objects.filter(
        membre=membre, confirmee_le__isnull=False
    )
    letzte = [
        zahlungen.aggregate(x=Max("date_paiement"))["x"],
        zahlungen.aggregate(x=Max("created_at"))["x"],
        bestellungen.aggregate(x=Max("date_paiement_confirme"))["x"],
        gutscheine.aggregate(x=Max("date_paiement_confirme"))["x"],
        tipps.aggregate(x=Max("confirmee_le"))["x"],
    ]
    jahre = [timezone.localtime(z).year for z in letzte if z]
    tag = eingaenge.aggregate(x=Max("datum"))["x"]
    if tag:
        jahre.append(tag.year)
    if not jahre:
        return "", None
    ort = f"{membre.code_postal_de} {membre.ville_de}".strip()
    inhalt = {
        "name": f"{membre.prenom} {membre.nom}",
        "anschrift": ", ".join(t for t in (membre.adresse_de, ort, membre.pays) if t),
        "bestellungen": [
            {
                "nummer": c.numero_commande,
                "empfaenger": c.nom_destinataire,
                "anschrift": f"{c.adresse_livraison}, {c.code_postal_livraison} "
                f"{c.ville_livraison}",
            }
            for c in bestellungen
        ],
        "eingaenge": [
            {"datum": f"{e.datum:%d.%m.%Y}", "text": e.verwendungszweck or e.libelle}
            for e in eingaenge
        ],
    }
    # Fristbeginn : Ende des Kalenderjahres der letzten Zahlung (§ 147 Abs. 4 AO).
    return json.dumps(inhalt, ensure_ascii=False), date(
        max(jahre) + settings.ZAHLUNGSARCHIV_JAHRE, 12, 31
    )


# --- Anonymisieren ----------------------------------------------------------------------------


class _Lauf:
    def __init__(self):
        self.zahlen: dict[str, int] = {}
        self.dateien = []

    def _zaehle(self, label, n):
        if n:
            self.zahlen[label] = self.zahlen.get(label, 0) + n

    def loesche(self, label, **filter_):
        qs = _m(label).objects.filter(**filter_)
        n = qs.count()
        qs.delete()
        self._zaehle(label, n)

    def leere(self, label, felder, **filter_):
        self._zaehle(label, _m(label).objects.filter(**filter_).update(**felder))

    def datei(self, label, feld, **filter_):
        """Datei aus dem Speicher und Verweis aus der Zeile entfernen."""
        for obj in _m(label).objects.filter(**filter_).exclude(**{feld: ""}):
            datei = getattr(obj, feld)
            if not datei:
                continue
            self.dateien.append((datei.storage, datei.name))
            null = obj._meta.get_field(feld).null
            type(obj).objects.filter(pk=obj.pk).update(**{feld: None if null else ""})
            self._zaehle(label, 1)

    def dateien_loeschen(self):
        for storage, name in self.dateien:
            try:
                storage.delete(name)
            except Exception:
                logger.exception("Datei nicht gelöscht (Anonymisierung)")


def anonymisiere(membre, user, *, durch, vorgang=None, grund="") -> Loeschvorgang:
    """Unumkehrbar. Wirft `NichtMoeglich`, wenn noch etwas offen ist."""
    with transaction.atomic():
        if user is not None:
            user = User.objects.select_for_update().get(pk=user.pk)
        if membre is not None:
            membre = Membre.objects.select_for_update().get(pk=membre.pk)
        gruende = hindernisse(membre, user, durch=durch)
        if gruende:
            raise NichtMoeglich(gruende)
        name = _name(membre, user)
        mails = {m for m in ((user and user.email), (membre and membre.email)) if m}
        archiv, bis = _archiv(membre)
        lauf = _Lauf()
        nummernstand = _membre_daten(lauf, membre) if membre is not None else ""
        if user is not None:
            _konto_daten(lauf, user)
        _momentaufnahmen(lauf, membre, user, name, mails)
        betroffen = [str(o.pk) for o in (membre, user) if o is not None]
        for label in ("axes.AccessAttempt", "axes.AccessLog", "axes.AccessFailureLog"):
            lauf.loesche(label, username__in=mails)
        lauf.leere("admin.LogEntry", {"object_repr": NAME}, object_id__in=betroffen)
        # Zuletzt die Fiche und das Konto selbst.
        kennung = secrets.token_hex(6)
        neue_mail = f"anonym-{kennung}@{MAIL_DOMAIN}"
        if membre is not None:
            _fiche_leeren(lauf, membre, kennung, neue_mail)
        if user is not None:
            _konto_leeren(user, neue_mail)

        if vorgang is None:
            vorgang = Loeschvorgang.objects.filter(
                Q(user=user) if user else Q(membre=membre), status=Loeschvorgang.Status.BEANTRAGT
            ).first() or Loeschvorgang(grund=grund)
        vorgang.membre, vorgang.user = membre, user
        vorgang.status = Loeschvorgang.Status.ANONYMISIERT
        vorgang.entschieden_am, vorgang.entschieden_von = timezone.now(), durch
        vorgang.archiv, vorgang.aufbewahren_bis = archiv, bis
        vorgang.nummernstand = nummernstand
        vorgang.ergebnis = {"geaendert": lauf.zahlen}
        vorgang.save()

        from .tasks import abschluss_mail

        ziel = next(iter(mails), "")
        transaction.on_commit(lauf.dateien_loeschen, robust=True)
        transaction.on_commit(lambda: abschluss_mail.delay(ziel, bis is not None), robust=True)
    vorgang.ergebnis["restfunde"] = restfunde(name, mails)
    vorgang.save(update_fields=["ergebnis"])
    return vorgang


def _name(membre, user) -> str:
    if membre is not None:
        return f"{membre.prenom} {membre.nom}".strip()
    fan = getattr(user, "fan_profil", None)
    return f"{fan.prenom} {fan.nom}".strip() if fan else ""


def _membre_daten(lauf, membre) -> str:
    m = {"membre": membre}
    lauf.datei("verein.OrgaPerson", "foto", **m)
    # Rein persönlich : weg.
    for label in (
        "membres.MembreFaehigkeit",
        "adhesions.Mitgliedskarte",
        "communaute.ChatEinstellung",
        "projets.HilfeAngebot",
        "verein.OrgaPerson",
        "boutique.PanierReservierung",
    ):
        lauf.loesche(label, **m)
    # Freitexte : leer.
    lauf.leere("cotisations.Zahlungshinweis", {"nachricht": ""}, **m)
    lauf.leere(
        "cotisations.Zahlungskorrektur",
        {"status": "zurueckgezogen"},
        membre=membre,
        status="offen",
    )
    lauf.leere(
        "cotisations.Zahlungskorrektur",
        {"begruendung": "", "entscheidung_grund": "", "folgen": []},
        **m,
    )
    for modell in ("cotisations.Cotisation", "boutique.Commande"):
        lauf.leere(
            "cotisations.Teilzahlung",
            {"notiz": ""},
            objekt_id__in=_m(modell).objects.filter(membre=membre).values("pk"),
        )
    lauf.leere("cotisations.HistoriqueStatutCotisation", {"motif": ""}, cotisation__membre=membre)
    lauf.leere(
        "cotisations.Zahlungseingang",
        {"libelle": "Zahlung", "verwendungszweck": "", "hinweis": ""},
        **m,
    )
    lauf.leere("cotisations.Cotisation", {"auftragsmail_stand": ""}, **m)
    lauf.leere("evenements.Inscription", {"regime_alimentaire": "", "remarques": ""}, **m)
    lauf.leere(
        "evenements.Covoiturage",
        {"vehicule": "", "remarques": "", "lieu_rendez_vous": "", "lieu_rendez_vous_maps_url": ""},
        conducteur=membre,
    )
    lauf.leere("evenements.ReservationCovoiturage", {"point_prise_en_charge": ""}, **m)
    lauf.leere("boutique.Reservierung", {"bemerkung": ""}, **m)
    lauf.leere(
        "boutique.Commande",
        {
            "nom_destinataire": NAME,
            "adresse_livraison": "",
            "code_postal_livraison": "",
            "ville_livraison": "",
            "telephone_livraison": "",
            "numero_suivi": "",
        },
        **m,
    )
    lauf.leere("boutique.Retour", {"commentaire": ""}, commande__membre=membre)
    lauf.leere("projets.ProjetBewerbung", {"nachricht": ""}, **m)
    # Private Nachrichten : Inhalt weg, die Unterhaltung der anderen bleibt lesbar.
    nachricht = {"contenu": ENTFERNT, "daten": None, "art": "text"}
    arten = ["text", "gif", "treffpunkt"]  # Umfragen bleiben : andere haben abgestimmt
    lauf.leere("communaute.MessagePrive", nachricht, expediteur=membre, art__in=arten)
    lauf.leere("communaute.MessageGroupe", nachricht, auteur=membre, art__in=arten)
    # Familie und Rabatt-Nachweise.
    from apps.adhesions.familie import neues_einladungs_token

    jetzt = timezone.now()
    lauf.leere(
        "adhesions.FamilienKind",
        {
            "vorname": "",
            "nachname": "",
            "kartennummer": "",
            "einwilligung_von": None,
            "anonymisiert_am": jetzt,
        },
        souscription__membre=membre,
        anonymisiert_am__isnull=True,
    )
    for e in _m("adhesions.FamilienErwachsener").objects.filter(
        Q(souscription__membre=membre) | Q(membre=membre), anonymisiert_am__isnull=True
    ):
        lauf.leere(
            "adhesions.FamilienErwachsener",
            {
                "vorname": "",
                "nachname": "",
                "email": "",
                "token": neues_einladungs_token(),
                "membre": None,
                "registrierung_user": None,
                "anonymisiert_am": jetzt,
            },
            pk=e.pk,
        )
    lauf.leere(
        "adhesions.MitgliedschaftsAntrag",
        {"vorname": "", "nachname": "", "email": "", "einwilligung_von": None},
        souscription__membre=membre,
    )
    lauf.datei("adhesions.JustificatifRabais", "fichier", souscription__membre=membre)
    # Kandidaturen : Foto, Nachweise und Selbstdarstellung weg ; Ergebnis und Protokoll bleiben.
    lauf.datei("wahlen.KandidatPerson", "foto", **m)
    lauf.datei("wahlen.Nachweis", "datei", person__membre=membre)
    lauf.leere("wahlen.Kandidatur", {"vorstellung": "", "leitsatz": ""}, einreicher=membre)
    lauf.datei("membres.Membre", "photo", pk=membre.pk)
    praefix = "-".join(membre.numero_membre.split("-")[:2]) + "-"
    letzte = (
        Membre.objects.filter(numero_membre__startswith=praefix).order_by("-numero_membre").first()
    )
    return letzte.numero_membre if letzte else ""


def _konto_daten(lauf, user) -> None:
    u = {"user": user}
    for label in (
        "accounts.DeviceSession",
        "accounts.EmailOTP",
        "accounts.Passkey",
        "otp_totp.TOTPDevice",
        "token_blacklist.OutstandingToken",
        "admin.LogEntry",
        "notifications.TelegramVerknuepfung",
        "notifications.Geburtstagsgruss",
        "notifications.PushAbo",
        "tresor.TresorZugang",
        "tresor.TresorLesung",
        "notifications.PushEinstellung",
        "aktivitaet.Nutzung",
        "rbac.UserRoleAssignment",
        "eintritt.EinlassHelfer",
        "kalender.TerminEinladung",
    ):
        lauf.loesche(label, **u)
    lauf.loesche("notifications.Notification", destinataire=user)
    lauf.loesche("reisen.ChecklistePunkt", besitzer=user)
    lauf.datei("regionen.Verantwortlicher", "foto", **u)
    lauf.loesche("regionen.Verantwortlicher", **u)
    lauf.leere(
        "reisen.ReiseTeilnehmer",
        {"nachricht": "", "notiz": "", "geburtsdatum": None, "unterkunft_eigen": ""},
        **u,
    )
    lauf.leere("regionen.FanProfil", {"prenom": VORNAME, "nom": NACHNAME, "standort": None}, **u)
    lauf.leere("support.Ticket", {"name": NAME, "betreff": ENTFERNT}, **u)
    lauf.leere("support.TicketNachricht", {"text": ENTFERNT}, ticket__user=user)
    lauf.leere("aktivitaet.RechtePosition", {"name": NAME, "email": "", "notiz": ""}, **u)
    # Protokoll : der Vorgang bleibt nachvollziehbar, IP-Adresse und Gerät nicht.
    lauf.leere("accounts.AuditLogEntry", {"ip_address": None, "user_agent": ""}, **u)
    lauf.leere("aktivitaet.Auffaelligkeit", {"ip_address": None, "details": {}}, **u)
    lauf.leere("aktivitaet.Sperre", {"details": {}}, **u)
    # Eine Freigabe dürfte das geleerte Konto nicht wieder einschalten.
    lauf.leere("aktivitaet.Sperre", {"aufgehoben_am": timezone.now()}, aufgehoben_am=None, **u)
    for e in AuditLogEntry.objects.filter(user=user, metadata__has_key="email_masked"):
        e.metadata.pop("email_masked")
        e.save(update_fields=["metadata"])


def _momentaufnahmen(lauf, membre, user, name, mails) -> None:
    """Gespeicherte Namen, die nicht über die Fiche laufen."""
    if user is not None:
        lauf.leere("regionen.Beitrag", {"autor_name": NAME}, autor=user)
        lauf.leere("regionen.Veranstaltung", {"ersteller_name": NAME}, erstellt_von=user)
        lauf.leere("finances.FinanzProtokoll", {"benutzer_name": NAME}, benutzer=user)
    # Hinweise in der Glocke anderer (z. B. „Löschantrag: …“) nennen den Namen.
    for begriff in (name, *mails):
        if len(begriff) >= 6:
            lauf.loesche("notifications.Notification", titre__icontains=begriff)
            lauf.loesche("notifications.Notification", message__icontains=begriff)
    if membre is not None:
        lauf.leere("projets.ProjetAktivitaet", {"akteur_name": NAME}, akteur=membre)


def _fiche_leeren(lauf, membre, kennung, mail) -> None:
    """Für Berichte bleiben Geburtsjahr, Geschlecht, Bundesland, Land und Beitrittsmonat."""
    Membre.objects.filter(pk=membre.pk).update(
        numero_membre=f"ANON-{kennung.upper()}",
        prenom=VORNAME,
        nom=NACHNAME,
        date_naissance=date(membre.date_naissance.year, 1, 1),
        sexe=membre.sexe or Sexe.NON_RENSEIGNE,
        email=mail,
        telephone="",
        cin=None,
        passeport=None,
        adresse_de="",
        code_postal_de="",
        ville_de="",
        ville_origine_tn="",
        gouvernorat_tn="",
        statut=StatutMembre.INACTIF,
        date_adhesion=membre.date_adhesion.replace(day=1),
        rapprochement_ecarte=True,
    )
    membre.refresh_from_db()


def _konto_leeren(user, mail) -> None:
    user.email = mail
    user.set_unusable_password()
    user.role = Role.MEMBRE
    user.is_active = user.is_staff = user.require_2fa = False
    user.ui_praeferenzen = {}
    user.geburtsdatum = None
    user.last_known_ip = user.trusted_device_token = user.notes_securite = None
    user.last_successful_login = user.last_login = None
    user.save()


# --- Nachkontrolle ----------------------------------------------------------------------------


def restfunde(name: str, mails) -> dict[str, int]:
    """Wo Name oder E-Mail noch in Texten stehen (z. B. von anderen erwähnt) : nur Anzahl je
    Bereich, damit jemand von Hand nachsehen kann."""
    begriffe = [b for b in (name, *mails) if b and len(b) >= 6]
    funde = {}
    if not begriffe:
        return funde
    for modell in apps.get_models():
        if not modell.__module__.startswith("apps.") or modell is Loeschvorgang:
            continue
        bedingung = Q()
        ausdruecke = {}
        for feld in modell._meta.concrete_fields:
            if isinstance(feld, models.JSONField):
                ausdruecke[f"_t_{feld.name}"] = Cast(feld.name, TextField())
                ziel = f"_t_{feld.name}"
            elif type(feld) in (models.CharField, models.TextField, models.EmailField):
                ziel = feld.name
            else:
                continue
            for b in begriffe:
                bedingung |= Q(**{f"{ziel}__icontains": b})
        if bedingung:
            n = modell.objects.annotate(**ausdruecke).filter(bedingung).count()
            if n:
                funde[modell._meta.label] = n
    return funde


# --- Vorschläge und Fristen -------------------------------------------------------------------


def vorschlaege(heute=None, grenze: int = 50) -> list[Membre]:
    """Ehemalige Mitglieder, deren letzte Mitgliedschaft länger zurückliegt als die in der
    Datenschutzerklärung genannten 3 Jahre."""
    jahr = (heute or timezone.localdate()).year - settings.EHEMALIGE_AUFBEWAHRUNG_JAHRE
    return list(
        Membre.objects.filter(statut=StatutMembre.INACTIF, date_adhesion__year__lt=jahr)
        .exclude(email__endswith="@" + MAIL_DOMAIN)
        .exclude(historique_statuts__statut=StatutMembre.ACTIF, historique_statuts__annee__gte=jahr)
        .exclude(user__last_successful_login__year__gte=jahr)
        .select_related("user")[:grenze]
    )


def archive_loeschen(heute=None) -> int:
    """Täglich : abgelaufene Zahlungsarchive endgültig löschen."""
    return Loeschvorgang.objects.filter(aufbewahren_bis__lt=heute or timezone.localdate()).update(
        archiv="", aufbewahren_bis=None
    )

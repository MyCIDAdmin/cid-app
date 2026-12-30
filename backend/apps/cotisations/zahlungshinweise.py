"""Zahlungserinnerungen für alle Zahlungsarten und Hinweise von Hand (Wunsch Ghazi, 2026-12-28).

Eine offene Zahlung ist eine `Cotisation` (Mitgliedschaft, Veranstaltung, Projekt, Spende …), eine
Shop-Bestellung oder eine Tippspiel-Teilnahme ; alle werden als `Posten` gleich behandelt.

Fälligkeit : eigene Frist des Vorgangs (Zahlungsfrist der Veranstaltung oder der reservierten
Bestellung), sonst Auftragsdatum + `faellig_tage` der Regel. Veranstaltungen mit begrenzten Plätzen
und automatischer Stornierung (`zahlungsfrist_bis`) haben schon eine eigene Erinnerung
(apps.evenements) und bleiben hier außen vor.

Je Lauf geht pro Zahlung höchstens EINE Erinnerung hinaus, und nur wenn ihr Tag höchstens
`NACHHOL_TAGE` zurückliegt : beim Einschalten einer Regel werden alte Zahlungen also nicht auf einen
Schlag angemahnt, ein ausgefallener Lauf wird aber nachgeholt."""

import logging
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.notifications.email_cid import Texte, envoyer_email_cid
from apps.notifications.models import TypeNotification
from apps.notifications.services import email_module_actif, notifier

from .models import (
    Cotisation,
    ErinnerungsArt,
    ErinnerungsRegel,
    HinweisQuelle,
    MailStatus,
    StatutCotisation,
    Zahlungshinweis,
    Zahlungsverbindung,
)
from .teilzahlungen import bezahlt
from .zahlungsverbindung import iban_gruppiert

logger = logging.getLogger(__name__)

NACHHOL_TAGE = 2
SPERRE_MINUTEN = 60  # von Hand : derselbe Vorgang höchstens einmal je Stunde
OFFEN = (StatutCotisation.EN_ATTENTE, StatutCotisation.ECHOUEE)


@dataclass
class Posten:
    quelle: str
    id: object
    membre: object
    bezeichnung: str
    betrag: Decimal
    erstellt: date
    frist: date | None
    referenz: str
    link: str
    # Schon eingegangene Teilzahlungen ; `betrag` ist nur noch der offene Rest.
    bereits: Decimal = Decimal(0)

    def faellig(self, regel: ErinnerungsRegel | None) -> date | None:
        if self.frist:
            return self.frist
        return self.erstellt + timedelta(days=regel.faellig_tage) if regel else None


def _tag(wert) -> date | None:
    return timezone.localtime(wert).date() if wert else None


def referenz_fuer(cotisation: Cotisation) -> str:
    """Kurzer, fester Verwendungszweck einer Zahlung."""
    return f"CID-{cotisation.id.hex[:8].upper()}"


def _posten_cotisation(c: Cotisation) -> Posten:
    frist = None
    if c.type_article == "evenement":
        for anmeldung in c.inscription_evenement.all():
            frist = _tag(anmeldung.zahlungsfrist_bis) or anmeldung.evenement.date_limite_paiement
    bereits = bezahlt(HinweisQuelle.COTISATION, c.id)
    return Posten(
        HinweisQuelle.COTISATION,
        c.id,
        c.membre,
        c.libelle,
        max(c.montant - bereits, Decimal(0)),
        _tag(c.created_at),
        frist,
        referenz_fuer(c),
        f"/cotisation?paiement={c.id}",
        bereits,
    )


def _posten_commande(b) -> Posten:
    bereits = bezahlt(HinweisQuelle.COMMANDE, b.id)
    return Posten(
        HinweisQuelle.COMMANDE,
        b.id,
        b.membre,
        f"Shop {b.numero_commande}",
        max(b.montant_du - bereits, Decimal(0)),
        _tag(b.created_at),
        _tag(b.zahlung_bis),
        b.numero_commande,
        f"/boutique?onglet=commandes&commande={b.id}",
        bereits,
    )


def _posten_tippspiel(t) -> Posten:
    return Posten(
        HinweisQuelle.TIPPSPIEL,
        t.id,
        t.membre,
        f"Tippspiel {t.tippspiel.titre}",
        t.tippspiel.montant_participation or Decimal(0),
        _tag(t.created_at),
        None,
        f"TIPP-{t.id.hex[:8].upper()}",
        "/live?tab=tippspiel",
    )


def _offene_cotisations():
    return (
        Cotisation.objects.filter(statut__in=OFFEN)
        .select_related("membre__user")
        .prefetch_related("inscription_evenement__evenement")
    )


def _offene_commandes():
    from apps.boutique.zahlungen import offene_bestellungen

    return offene_bestellungen().select_related("membre__user")


def _offene_teilnahmen():
    from apps.communaute.models import StatutPaiementTeilnahme, TippspielTeilnahme

    return TippspielTeilnahme.objects.filter(
        statut_paiement=StatutPaiementTeilnahme.EN_ATTENTE
    ).select_related("membre__user", "tippspiel")


def offene_posten(quelle: str, ids) -> list[Posten]:
    """Offene Vorgänge zu den angegebenen IDs (bezahlte, stornierte, unbekannte fehlen)."""
    if quelle == HinweisQuelle.COTISATION:
        return [_posten_cotisation(c) for c in _offene_cotisations().filter(id__in=ids)]
    if quelle == HinweisQuelle.COMMANDE:
        return [
            p for p in map(_posten_commande, _offene_commandes().filter(id__in=ids)) if p.betrag
        ]
    return [_posten_tippspiel(t) for t in _offene_teilnahmen().filter(id__in=ids)]


def _posten_der_art(art: str):
    if art == ErinnerungsArt.BOUTIQUE:
        return [p for p in map(_posten_commande, _offene_commandes()) if p.betrag]
    if art == ErinnerungsArt.TIPPSPIEL:
        return [_posten_tippspiel(t) for t in _offene_teilnahmen()]
    offene = _offene_cotisations().filter(type_article=art)
    if art == ErinnerungsArt.EVENEMENT:
        offene = offene.exclude(inscription_evenement__zahlungsfrist_bis__isnull=False)
    return [_posten_cotisation(c) for c in offene]


# --- Texte ------------------------------------------------------------------------------------


def _euro(betrag: Decimal) -> str:
    return f"{betrag:.2f}".replace(".", ",") + " €"


def _texte(posten: Posten, faellig: date | None, nachricht: str) -> dict[str, Texte]:
    v = Zahlungsverbindung.get_solo()
    ueberfaellig = faellig is not None and faellig < timezone.localdate()
    name = posten.membre.prenom

    def details(lb):
        zeilen = [(lb[0], posten.bezeichnung), (lb[1], _euro(posten.betrag))]
        if posten.bereits:
            zeilen.append((lb[5], _euro(posten.bereits)))
        if faellig:
            zeilen.append((lb[2], faellig.strftime(lb[7])))
        zeilen.append((lb[3], posten.referenz))
        if v.iban:
            zeilen += [(lb[4], v.kontoinhaber), ("IBAN", iban_gruppiert(v.iban))]
        if v.paypal_email:
            zeilen.append(("PayPal", v.paypal_email))
        return zeilen

    de = ["Hallo " + name + ","]
    fr = ["Bonjour " + name + ","]
    ar = ["مرحبا " + name + "،"]
    if ueberfaellig:
        de.append("diese Zahlung ist überfällig. Bitte überweise den Betrag so bald wie möglich.")
        fr.append("ce paiement est en retard. Merci de régler le montant dès que possible.")
        ar.append("تأخر دفع هذا المبلغ. نرجو تسديده في أقرب وقت ممكن.")
    else:
        de.append("diese Zahlung ist noch offen. Bitte denk daran, sie zu begleichen.")
        fr.append("ce paiement est encore ouvert. Merci de penser à le régler.")
        ar.append("هذا المبلغ لم يُدفع بعد. نرجو ألا تنسى تسديده.")
    if nachricht:
        for absaetze in (de, fr, ar):
            absaetze.append(nachricht)
    de.append("Schon bezahlt? Dann ist nichts zu tun, die Bestätigung folgt.")
    fr.append("Déjà payé ? Vous n'avez rien à faire, la confirmation suivra.")
    ar.append("هل دفعت بالفعل؟ لا داعي لأي إجراء، سيصلك التأكيد لاحقًا.")
    return {
        "de": Texte(
            titre="Zahlung überfällig" if ueberfaellig else "Offene Zahlung",
            paragraphes=de,
            details=details(
                (
                    "Wofür",
                    "Betrag",
                    "Fällig am",
                    "Verwendungszweck",
                    "Empfänger",
                    "Schon bezahlt",
                    "",
                    "%d.%m.%Y",
                )
            ),
            cta="Jetzt ansehen",
        ),
        "fr": Texte(
            titre="Paiement en retard" if ueberfaellig else "Paiement ouvert",
            paragraphes=fr,
            details=details(
                (
                    "Objet",
                    "Montant",
                    "À régler le",
                    "Référence",
                    "Bénéficiaire",
                    "Déjà payé",
                    "",
                    "%d/%m/%Y",
                )
            ),
            cta="Voir maintenant",
        ),
        "ar": Texte(
            titre="دفعة متأخرة" if ueberfaellig else "دفعة غير مسددة",
            paragraphes=ar,
            details=details(
                (
                    "الموضوع",
                    "المبلغ",
                    "تاريخ الاستحقاق",
                    "المرجع",
                    "المستفيد",
                    "المدفوع",
                    "",
                    "%d/%m/%Y",
                )
            ),
            cta="عرض الآن",
        ),
    }


# --- Versand ----------------------------------------------------------------------------------


def _hinweis_anlegen(posten: Posten, faellig, *, nachricht="", offset=None, von=None):
    """Protokoll + Glocke (samt Telegram/Push) sofort, E-Mail über Celery. `None`, wenn diese
    automatische Erinnerung schon gesendet wurde."""
    from .tasks import sende_zahlungshinweis_mail

    user = posten.membre.user
    if not email_module_actif("cotisations"):
        mail = MailStatus.AUS
    elif not _adresse(posten.membre):
        mail = MailStatus.KEINE_ADRESSE
    else:
        mail = MailStatus.GEPLANT
    try:
        with transaction.atomic():
            hinweis = Zahlungshinweis.objects.create(
                quelle=posten.quelle,
                objekt_id=posten.id,
                membre=posten.membre,
                automatisch=offset is not None,
                tage_offset=offset,
                faellig_am=faellig,
                nachricht=nachricht,
                in_app=user is not None,
                mail_status=mail,
                gesendet_von=von,
            )
    except IntegrityError:
        return None
    franzoesisch = getattr(user, "langue_preferee", "") == "fr"
    if franzoesisch:
        titel = f"Paiement ouvert : {posten.bezeichnung}"
        text = f"{_euro(posten.betrag)}" + (f", à régler le {faellig:%d/%m/%Y}" if faellig else "")
    else:
        titel = f"Offene Zahlung: {posten.bezeichnung}"
        text = f"{_euro(posten.betrag)}" + (f", fällig am {faellig:%d.%m.%Y}" if faellig else "")
    if nachricht:
        text = f"{text}. {nachricht}"
    notifier(
        user, TypeNotification.ZAHLUNGSHINWEIS, titre=titel[:200], message=text, lien=posten.link
    )
    if mail == MailStatus.GEPLANT:
        transaction.on_commit(lambda: sende_zahlungshinweis_mail.delay(str(hinweis.id)))
    return hinweis


def _adresse(membre) -> str:
    return (membre.user.email if membre.user else "") or membre.email or ""


def versende_mail(hinweis_id: str) -> str:
    hinweis = (
        Zahlungshinweis.objects.select_related("membre__user")
        .filter(pk=hinweis_id, mail_status=MailStatus.GEPLANT)
        .first()
    )
    if hinweis is None:
        return "nichts"
    posten = next(iter(offene_posten(hinweis.quelle, [hinweis.objekt_id])), None)
    if posten is None:  # inzwischen bezahlt oder storniert
        hinweis.delete()
        return "erledigt"
    texte = _texte(posten, hinweis.faellig_am, hinweis.nachricht)
    ok = envoyer_email_cid(
        sujet=f"{texte['de'].titre}: {posten.bezeichnung}",
        destinataire=_adresse(posten.membre),
        textes=texte,
        lien=posten.link,
        fail_silently=True,
    )
    hinweis.mail_status = MailStatus.GESENDET if ok else MailStatus.FEHLER
    hinweis.save(update_fields=["mail_status"])
    return hinweis.mail_status


def sende_von_hand(quelle: str, ids, *, nachricht: str, von) -> dict[str, str]:
    """ID → „gesendet“, „gesperrt“ (vor Kurzem schon gesendet), „kein_kontakt“, „nicht_offen“."""
    ergebnis = {str(i): "nicht_offen" for i in ids}
    regeln = {r.art: r for r in ErinnerungsRegel.objects.all()}
    seit = timezone.now() - timedelta(minutes=SPERRE_MINUTEN)
    gesperrt = set(
        Zahlungshinweis.objects.filter(
            quelle=quelle, objekt_id__in=ids, automatisch=False, gesendet_am__gte=seit
        ).values_list("objekt_id", flat=True)
    )
    arten = dict(Cotisation.objects.filter(id__in=ids).values_list("id", "type_article"))
    for posten in offene_posten(quelle, ids):
        art = arten.get(posten.id) or (
            ErinnerungsArt.BOUTIQUE
            if quelle == HinweisQuelle.COMMANDE
            else ErinnerungsArt.TIPPSPIEL
        )
        if posten.id in gesperrt:
            ergebnis[str(posten.id)] = "gesperrt"
        elif posten.membre.user is None and not _adresse(posten.membre):
            ergebnis[str(posten.id)] = "kein_kontakt"
        else:
            regel = regeln.get(art)
            faellig = posten.faellig(regel if regel and regel.aktiv else None)
            _hinweis_anlegen(posten, faellig, nachricht=nachricht, von=von)
            ergebnis[str(posten.id)] = "gesendet"
    return ergebnis


def faelliger_offset(regel: ErinnerungsRegel, posten: Posten, heute: date) -> int | None:
    """Welche Erinnerung ist heute dran ? Die späteste, deren Tag erreicht ist."""
    faellig = posten.faellig(regel)
    treffer = []
    for offset in [*(-t for t in regel.tage_vor), *regel.tage_nach]:
        tag = faellig + timedelta(days=offset)
        if tag > posten.erstellt and 0 <= (heute - tag).days <= NACHHOL_TAGE:
            treffer.append(offset)
    return max(treffer) if treffer else None


def sende_faellige_erinnerungen(heute: date | None = None) -> dict:
    heute = heute or timezone.localdate()
    ergebnis = {}
    for regel in ErinnerungsRegel.objects.filter(aktiv=True):
        gesendet = 0
        for posten in _posten_der_art(regel.art):
            if posten.membre.user is None and not _adresse(posten.membre):
                continue
            offset = faelliger_offset(regel, posten, heute)
            if offset is None:
                continue
            # Eine spätere Erinnerung ist schon raus (z. B. Regel geändert) : keine frühere mehr.
            if Zahlungshinweis.objects.filter(
                quelle=posten.quelle, objekt_id=posten.id, automatisch=True, tage_offset__gte=offset
            ).exists():
                continue
            try:
                if _hinweis_anlegen(posten, posten.faellig(regel), offset=offset):
                    gesendet += 1
            except Exception:  # ein Vorgang darf die übrigen nicht aufhalten
                logger.exception("Zahlungserinnerung fehlgeschlagen: %s %s", regel.art, posten.id)
        ergebnis[regel.art] = gesendet
        logger.info("sende_faellige_erinnerungen: art=%s gesendet=%s", regel.art, gesendet)
    return ergebnis

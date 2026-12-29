"""Auftragsbestätigung und Zahlungsbeleg per E-Mail (Wunsch Ghazi, 2026-12-29).

Wer etwas Kostenpflichtiges bucht (Mitgliedschaft, weitere Personen, Veranstaltung, Projekt,
Spende, Beitragsartikel, Tippspiel ; der Shop nutzt dieselben Bausteine), bekommt eine E-Mail mit
Betrag, Bankdaten und Verwendungszweck. Ist die Zahlung bestätigt, folgt eine zweite E-Mail mit dem
Beleg.

Die Auftragsbestätigung geht erst nach `VERZOEGERUNG` hinaus : wer gleich noch ein Kind dazubucht
oder das Angebot wechselt, bekommt eine E-Mail mit dem endgültigen Betrag, und bei Barzahlung vor
Ort kommt nur der Beleg. Ändert sich der Auftrag später, folgt eine aktualisierte Bestätigung.
"""

import logging
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.notifications.email_cid import Texte, envoyer_email_cid
from apps.notifications.services import email_module_actif

from .models import Cotisation, StatutCotisation, Zahlungsverbindung
from .zahlungshinweise import OFFEN, _adresse, _euro, _posten_cotisation, _posten_tippspiel
from .zahlungsverbindung import iban_gruppiert

logger = logging.getLogger(__name__)

VERZOEGERUNG = 60  # Sekunden

_FELDER = {
    "de": {
        "wofuer": "Wofür",
        "betrag": "Betrag",
        "bis": "Zahlbar bis",
        "zweck": "Verwendungszweck",
        "empfaenger": "Empfänger",
        "bezahlt_am": "Bezahlt am",
        "beleg": "Belegnummer",
    },
    "fr": {
        "wofuer": "Objet",
        "betrag": "Montant",
        "bis": "À régler avant le",
        "zweck": "Référence du virement",
        "empfaenger": "Bénéficiaire",
        "bezahlt_am": "Payé le",
        "beleg": "Numéro de reçu",
    },
    "ar": {
        "wofuer": "الموضوع",
        "betrag": "المبلغ",
        "bis": "الدفع قبل",
        "zweck": "مرجع التحويل",
        "empfaenger": "المستفيد",
        "bezahlt_am": "تاريخ الدفع",
        "beleg": "رقم الإيصال",
    },
}
_ANREDE = {"de": "Hallo {},", "fr": "Bonjour {},", "ar": "مرحبا {}،"}

#: Die Bezeichnungen im Zahlungsregister sind französisch ; hier in der Sprache des Mailblocks.
_BEZEICHNUNG = {
    "Adhésion ": {"de": "Mitgliedschaft: ", "ar": "العضوية: "},
    "Inscription — ": {"de": "Anmeldung: ", "ar": "التسجيل: "},
    "Don libre à l'association": {"de": "Spende an den Verein", "ar": "تبرع للجمعية"},
}


def bezeichnung(text: str, sprache: str) -> str:
    for anfang, ersatz in _BEZEICHNUNG.items():
        if sprache in ersatz and text.startswith(anfang):
            rest = text[len(anfang) :]
            # „CID Mitgliedschaft 2027 — Basic“ sagt schon selbst, worum es geht.
            doppelt = ersatz[sprache].rstrip(": ") in rest
            return rest if doppelt else ersatz[sprache] + rest
    return text


def _datum(tag, sprache: str) -> str:
    return tag.strftime("%d.%m.%Y" if sprache == "de" else "%d/%m/%Y")


def zahlungszeilen(sprache: str, *, betrag: Decimal, referenz: str, frist=None) -> list:
    """Betrag, Frist, Verwendungszweck und Kontodaten des Vereins für den Detailblock der Mail."""
    f = _FELDER[sprache]
    v = Zahlungsverbindung.get_solo()
    zeilen = [(f["betrag"], _euro(betrag))]
    if frist:
        zeilen.append((f["bis"], _datum(frist, sprache)))
    zeilen.append((f["zweck"], referenz))
    if v.iban:
        zeilen += [(f["empfaenger"], v.kontoinhaber), ("IBAN", iban_gruppiert(v.iban))]
        if v.bic:
            zeilen.append(("BIC", v.bic))
        if v.bank:
            zeilen.append(("Bank", v.bank))
    if v.paypal_email:
        hinweis = v.paypal_hinweis_de if sprache == "de" else v.paypal_hinweis_fr
        zeilen.append(
            (
                "PayPal",
                f"{v.paypal_email} ({hinweis})" if hinweis and sprache != "ar" else v.paypal_email,
            )
        )
    return zeilen


def anrede(sprache: str, membre) -> str:
    return _ANREDE[sprache].format(membre.prenom)


# --- Auftragsbestätigung ----------------------------------------------------------------------


def bestaetige_auftrag(cotisation: Cotisation) -> None:
    """Nach dem Anlegen oder Ändern einer offenen Zahlung aufrufen."""
    from .tasks import sende_auftragsbestaetigung_task

    pk = str(cotisation.pk)
    transaction.on_commit(
        lambda: sende_auftragsbestaetigung_task.apply_async(args=[pk], countdown=VERZOEGERUNG),
        robust=True,
    )


def _auftrag_texte(posten, *, geaendert: bool) -> dict[str, Texte]:
    inhalte = {
        "de": (
            "Dein Auftrag wurde geändert" if geaendert else "Danke für deinen Auftrag",
            (
                "dein Auftrag hat sich geändert. Es gilt jetzt dieser Betrag."
                if geaendert
                else "wir haben deinen Auftrag erhalten."
            ),
            "Bitte überweise den Betrag und gib den Verwendungszweck genau so an. Nur so können "
            "wir deine Zahlung zuordnen.",
            "Sobald deine Zahlung eingegangen ist, bekommst du eine Bestätigung mit dem Beleg.",
            "Zahlung ansehen",
        ),
        "fr": (
            "Votre commande a été modifiée" if geaendert else "Merci pour votre commande",
            (
                "votre commande a changé. Le montant ci-dessous est désormais valable."
                if geaendert
                else "nous avons bien reçu votre commande."
            ),
            "Merci de virer le montant en indiquant exactement la référence. C'est ce qui nous "
            "permet d'identifier votre paiement.",
            "Dès réception du paiement, vous recevrez une confirmation avec le reçu.",
            "Voir le paiement",
        ),
        "ar": (
            "تم تعديل طلبك" if geaendert else "شكرا على طلبك",
            "تغيّر طلبك. المبلغ التالي هو الصحيح الآن." if geaendert else "لقد استلمنا طلبك.",
            "نرجو تحويل المبلغ مع كتابة المرجع كما هو تماما حتى نتمكن من التعرف على دفعتك.",
            "بعد وصول الدفع ستتلقى تأكيدا مع الإيصال.",
            "عرض الدفع",
        ),
    }
    return {
        sprache: Texte(
            titre=titel,
            paragraphes=[anrede(sprache, posten.membre), *absaetze],
            details=[
                (_FELDER[sprache]["wofuer"], bezeichnung(posten.bezeichnung, sprache)),
                *zahlungszeilen(
                    sprache, betrag=posten.betrag, referenz=posten.referenz, frist=posten.frist
                ),
            ],
            cta=cta,
        )
        for sprache, (titel, *absaetze, cta) in inhalte.items()
    }


def _sende_auftrag(posten, *, geaendert: bool = False) -> bool:
    texte = _auftrag_texte(posten, geaendert=geaendert)
    return bool(
        envoyer_email_cid(
            sujet=f"{texte['de'].titre}: {bezeichnung(posten.bezeichnung, 'de')}",
            destinataire=_adresse(posten.membre),
            textes=texte,
            lien=posten.link,
            fail_silently=True,
        )
    )


def sende_auftragsbestaetigung(cotisation_id: str) -> str:
    c = (
        Cotisation.objects.select_related("membre__user")
        .prefetch_related("inscription_evenement__evenement")
        .filter(pk=cotisation_id, statut__in=OFFEN, montant__gt=0)
        .first()
    )
    if c is None:  # inzwischen bezahlt, storniert oder kostenlos
        return "nicht_offen"
    if not email_module_actif("cotisations") or not _adresse(c.membre):
        return "keine_mail"
    stand, vorher = f"{c.montant}|{c.libelle}", c.auftragsmail_stand
    # Nur ein Lauf gewinnt ; derselbe Stand wird nie zweimal verschickt.
    if vorher == stand or not Cotisation.objects.filter(pk=c.pk, auftragsmail_stand=vorher).update(
        auftragsmail_stand=stand
    ):
        return "schon_gesendet"
    if _sende_auftrag(_posten_cotisation(c), geaendert=bool(vorher)):
        return "gesendet"
    Cotisation.objects.filter(pk=c.pk).update(auftragsmail_stand=vorher)
    return "fehler"


def sende_tippspiel_bestaetigung(teilnahme_id: str) -> str:
    from apps.communaute.models import StatutPaiementTeilnahme, TippspielTeilnahme

    t = (
        TippspielTeilnahme.objects.select_related("membre__user", "tippspiel")
        .filter(pk=teilnahme_id, statut_paiement=StatutPaiementTeilnahme.EN_ATTENTE)
        .first()
    )
    if t is None or not email_module_actif("cotisations") or not _adresse(t.membre):
        return "keine_mail"
    return "gesendet" if _sende_auftrag(_posten_tippspiel(t)) else "fehler"


# --- Beleg nach der Zahlung -------------------------------------------------------------------


def beleg_nach_zahlung(cotisation: Cotisation) -> None:
    from .tasks import sende_zahlungsbeleg_task

    pk = str(cotisation.pk)
    transaction.on_commit(lambda: sende_zahlungsbeleg_task.delay(pk), robust=True)


def beleg_texte(membre, *, wofuer: str, betrag, bezahlt_am, belegnummer, anhang: bool) -> dict:
    inhalte = {
        "de": (
            "Zahlung bestätigt",
            "deine Zahlung ist eingegangen. Vielen Dank!",
            "Den Beleg findest du im Anhang.",
            "In der App ansehen",
        ),
        "fr": (
            "Paiement confirmé",
            "nous avons bien reçu votre paiement. Merci !",
            "Vous trouverez le reçu en pièce jointe.",
            "Voir dans l'application",
        ),
        "ar": (
            "تم تأكيد الدفع",
            "لقد استلمنا دفعتك. شكرا جزيلا!",
            "تجد الإيصال في المرفقات.",
            "عرض في التطبيق",
        ),
    }
    texte = {}
    for sprache, (titel, dank, hinweis, cta) in inhalte.items():
        f = _FELDER[sprache]
        details = [(f["wofuer"], bezeichnung(wofuer, sprache)), (f["betrag"], _euro(betrag))]
        if bezahlt_am:
            details.append((f["bezahlt_am"], _datum(timezone.localtime(bezahlt_am), sprache)))
        if belegnummer:
            details.append((f["beleg"], belegnummer))
        texte[sprache] = Texte(
            titre=titel,
            paragraphes=[anrede(sprache, membre), dank, *([hinweis] if anhang else [])],
            details=details,
            cta=cta,
        )
    return texte


def sende_zahlungsbeleg(cotisation_id: str) -> str:
    from .pdf import generate_receipt_pdf

    c = (
        Cotisation.objects.select_related("membre__user")
        .filter(pk=cotisation_id, statut=StatutCotisation.PAYEE)
        .first()
    )
    if c is None or not email_module_actif("cotisations") or not _adresse(c.membre):
        return "keine_mail"
    anhaenge = []
    try:
        anhaenge = [
            (
                f"Zahlungsbeleg-{c.reference_transaction or c.pk}.pdf",
                generate_receipt_pdf(c),
                "application/pdf",
            )
        ]
    except Exception:  # die Bestätigung kommt trotzdem an, den Beleg gibt es auch in der App
        logger.exception("Zahlungsbeleg konnte nicht erzeugt werden: %s", c.pk)
    texte = beleg_texte(
        c.membre,
        wofuer=c.libelle,
        betrag=c.montant,
        bezahlt_am=c.date_paiement,
        belegnummer=c.reference_transaction,
        anhang=bool(anhaenge),
    )
    ok = envoyer_email_cid(
        sujet=f"{texte['de'].titre}: {bezeichnung(c.libelle, 'de')}",
        destinataire=_adresse(c.membre),
        textes=texte,
        lien=f"/cotisation?paiement={c.pk}",
        anhaenge=anhaenge,
        fail_silently=True,
    )
    return "gesendet" if ok else "fehler"


def sende_tippspiel_zahlung(teilnahme_id: str) -> str:
    from apps.communaute.models import StatutPaiementTeilnahme, TippspielTeilnahme

    t = (
        TippspielTeilnahme.objects.select_related("membre__user", "tippspiel")
        .filter(pk=teilnahme_id, statut_paiement=StatutPaiementTeilnahme.CONFIRMEE)
        .first()
    )
    if t is None or not email_module_actif("cotisations") or not _adresse(t.membre):
        return "keine_mail"
    posten = _posten_tippspiel(t)
    texte = beleg_texte(
        t.membre,
        wofuer=posten.bezeichnung,
        betrag=posten.betrag,
        bezahlt_am=t.confirmee_le,
        belegnummer=posten.referenz,
        anhang=False,
    )
    ok = envoyer_email_cid(
        sujet=f"{texte['de'].titre}: {posten.bezeichnung}",
        destinataire=_adresse(t.membre),
        textes=texte,
        lien=posten.link,
        fail_silently=True,
    )
    return "gesendet" if ok else "fehler"

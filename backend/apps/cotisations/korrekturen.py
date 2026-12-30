"""Korrektur bestätigter Zahlungen mit Begründung und Genehmigung (Ghazi, 30.12.2026).

Beantragen darf, wer die Zahlung bestätigen darf. Genehmigen darf, wer auf der Matrix-Seite
`page_zahlungskorrekturen` schreiben kann, aber nie die Person, die den Antrag gestellt hat (auch
nicht der App-Administrator). Erst die Genehmigung ändert etwas.

Ausnahme : Wer eine Zahlung selbst versehentlich bestätigt hat, setzt sie innerhalb von 24 Stunden
ohne zweite Person zurück. Alle, die sonst genehmigen, werden informiert."""

from decimal import Decimal

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.accounts.models import ROLE_LEVELS, Role
from apps.accounts.services import users_role_at_least
from apps.rbac.models import NiveauAcces
from apps.rbac.services import has_admin_page_access

from . import bestaetigungen, korrekturmails, ruecknahme, teilzahlungen
from .models import (
    HinweisQuelle,
    HistoriqueStatutCotisation,
    KorrekturAktion,
    KorrekturStatus,
    StatutCotisation,
    Teilzahlung,
    TypeArticle,
    Zahlungskorrektur,
)

SEITE_GENEHMIGEN = "page_zahlungskorrekturen"
ZIEL = {
    KorrekturAktion.ZURUECKSETZEN: StatutCotisation.EN_ATTENTE,
    KorrekturAktion.ERSTATTET: StatutCotisation.REMBOURSEE,
    KorrekturAktion.STORNIERT: StatutCotisation.ANNULEE,
}
# Hier gehört der Betrag zu einem Angebot bzw. einer Anmeldung und ist nicht frei änderbar.
FESTER_BETRAG = (TypeArticle.ADHESION, TypeArticle.EVENEMENT)


def darf_genehmigen(user) -> bool:
    return has_admin_page_access(user, SEITE_GENEHMIGEN, required=NiveauAcces.LECTURE_ECRITURE)


def genehmigende(ohne=None):
    return [
        u
        for u in users_role_at_least(ROLE_LEVELS[Role.RH])
        if u.pk != getattr(ohne, "pk", None) and darf_genehmigen(u)
    ]


def ist_bezahlt(quelle: str, objekt) -> bool:
    if quelle == HinweisQuelle.COTISATION:
        return objekt.statut == StatutCotisation.PAYEE
    from apps.boutique.models import StatutCommande

    return objekt.date_paiement_confirme is not None and objekt.statut not in (
        StatutCommande.ANNULEE,
        StatutCommande.REMBOURSEE,
    )


def stand(quelle: str, objekt) -> dict:
    datum = (
        objekt.date_paiement
        if quelle == HinweisQuelle.COTISATION
        else objekt.date_paiement_confirme
    )
    return {
        "statut": objekt.statut,
        "betrag": str(teilzahlungen.betrag_von(quelle, objekt)),
        "datum": timezone.localtime(datum).date().isoformat() if datum else None,
        "mode_paiement": objekt.mode_paiement,
        "bezahlt": str(teilzahlungen.bezahlt(quelle, objekt.pk)),
    }


def _bezeichnung(quelle: str, objekt) -> str:
    return (
        objekt.libelle if quelle == HinweisQuelle.COTISATION else f"Shop {objekt.numero_commande}"
    )


def _pruefen(quelle: str, objekt, daten: dict) -> None:
    aktion = daten["aktion"]
    if aktion == KorrekturAktion.TEILZAHLUNG:
        teil = daten.get("teilzahlung")
        if teil is None or teil.quelle != quelle or teil.objekt_id != objekt.pk:
            raise ValidationError({"teilzahlung": "Diese Teilzahlung gehört nicht dazu."})
        if teil.storniert_am:
            raise ValidationError({"teilzahlung": "Diese Teilzahlung ist schon zurückgenommen."})
        if not teilzahlungen.ist_offen(quelle, objekt):
            raise ValidationError(
                {"aktion": "Die Zahlung ist vollständig bezahlt. Bitte setze sie zurück."}
            )
        return
    if not ist_bezahlt(quelle, objekt):
        raise ValidationError({"aktion": "Nur bestätigte Zahlungen brauchen eine Korrektur."})
    betrag = teilzahlungen.betrag_von(quelle, objekt)
    if aktion == KorrekturAktion.ZURUECKSETZEN:
        erhalten = daten.get("erhalten") or Decimal(0)
        if not 0 <= erhalten < betrag:
            raise ValidationError(
                {"erhalten": "Der eingegangene Betrag muss kleiner als der volle Betrag sein."}
            )
    elif aktion == KorrekturAktion.ANGABEN:
        neu = daten.get("neu_betrag")
        if not (neu or daten.get("neu_datum") or daten.get("neu_mode")):
            raise ValidationError({"aktion": "Bitte mindestens eine Angabe ändern."})
        if neu is not None and (
            quelle != HinweisQuelle.COTISATION or objekt.type_article in FESTER_BETRAG
        ):
            raise ValidationError(
                {
                    "neu_betrag": (
                        "Dieser Betrag steht fest. Ist weniger eingegangen, setze die Zahlung "
                        "zurück und gib den erhaltenen Betrag an."
                    )
                }
            )
        mode = daten.get("neu_mode")
        if mode and mode not in teilzahlungen.modes(quelle):
            raise ValidationError({"neu_mode": "Unbekannte Zahlungsart."})
    elif quelle != HinweisQuelle.COTISATION:
        raise ValidationError(
            {"aktion": "Bestellungen stornierst oder erstattest du in der Shop-Verwaltung."}
        )


def _folgen(quelle: str, objekt, aktion: str, *, vorschau: bool) -> list[dict]:
    if aktion not in ZIEL:
        return []
    if quelle == HinweisQuelle.COTISATION:
        return ruecknahme.zuruecknehmen(objekt, ZIEL[aktion], vorschau=vorschau)
    from apps.boutique.zahlungen import zahlung_zuruecknehmen

    return zahlung_zuruecknehmen(objekt, vorschau=vorschau)


def vorschau(quelle: str, objekt_id, daten: dict) -> list[dict]:
    with transaction.atomic():
        objekt = teilzahlungen.gesperrt(quelle, objekt_id)
        _pruefen(quelle, objekt, daten)
        return _folgen(quelle, objekt, daten["aktion"], vorschau=True)


def aktuelle_folgen(k: Zahlungskorrektur) -> list[dict]:
    """Für eine offene Korrektur frisch berechnet, sonst was wirklich geschehen ist."""
    if k.status != KorrekturStatus.OFFEN:
        return k.folgen
    with transaction.atomic():
        try:
            objekt = teilzahlungen.gesperrt(k.quelle, k.objekt_id)
        except ValidationError:
            return []
        return _folgen(k.quelle, objekt, k.aktion, vorschau=True)


def beantragen(quelle: str, objekt_id, daten: dict, von) -> Zahlungskorrektur:
    try:
        with transaction.atomic():
            objekt = teilzahlungen.gesperrt(quelle, objekt_id)
            _pruefen(quelle, objekt, daten)
            k = Zahlungskorrektur.objects.create(
                quelle=quelle,
                objekt_id=objekt.pk,
                membre=objekt.membre,
                bezeichnung=_bezeichnung(quelle, objekt)[:220],
                vorher=stand(quelle, objekt),
                beantragt_von=von,
                **daten,
            )
            k.sofort = daten["aktion"] == KorrekturAktion.ZURUECKSETZEN and bool(
                bestaetigungen.eigene_frische(quelle, [objekt.pk], von)
            )
            if k.sofort:
                _anwenden(k, objekt, von)
    except IntegrityError:
        raise ValidationError(
            {"objekt": "Für diese Zahlung wartet schon eine Korrektur auf die Genehmigung."}
        )
    if k.sofort:
        korrekturmails.sofort_zurueckgesetzt(k, genehmigende(ohne=von))
        korrekturmails.mitglied_informieren(k, objekt)
    else:
        korrekturmails.korrektur_beantragt(k, genehmigende(ohne=von))
    return k


def _offene(k: Zahlungskorrektur) -> Zahlungskorrektur:
    k = Zahlungskorrektur.objects.select_for_update().get(pk=k.pk)
    if k.status != KorrekturStatus.OFFEN:
        raise ValidationError({"detail": "Diese Korrektur wurde schon entschieden."})
    return k


def _pruefe_vier_augen(k: Zahlungskorrektur, user) -> None:
    if not darf_genehmigen(user):
        raise PermissionDenied("Dafür fehlt dir das Recht.")
    if k.beantragt_von_id == user.pk:
        raise PermissionDenied("Deine eigene Korrektur muss eine andere Person genehmigen.")


def _entschieden(k: Zahlungskorrektur, status: str, user, grund: str = "") -> None:
    k.status = status
    k.entschieden_von = user
    k.entschieden_am = timezone.now()
    k.entscheidung_grund = grund[:500]
    k.save()


def ablehnen(k: Zahlungskorrektur, user, grund: str) -> Zahlungskorrektur:
    if not grund.strip():
        raise ValidationError({"grund": "Bitte einen Grund angeben."})
    with transaction.atomic():
        k = _offene(k)
        _pruefe_vier_augen(k, user)
        _entschieden(k, KorrekturStatus.ABGELEHNT, user, grund.strip())
    korrekturmails.korrektur_entschieden(k)
    return k


def zurueckziehen(k: Zahlungskorrektur, user) -> Zahlungskorrektur:
    with transaction.atomic():
        k = _offene(k)
        if k.beantragt_von_id != user.pk:
            raise PermissionDenied("Nur die beantragende Person kann zurückziehen.")
        _entschieden(k, KorrekturStatus.ZURUECKGEZOGEN, user)
    return k


def genehmigen(k: Zahlungskorrektur, user) -> Zahlungskorrektur:
    with transaction.atomic():
        k = _offene(k)
        _pruefe_vier_augen(k, user)
        objekt = teilzahlungen.gesperrt(k.quelle, k.objekt_id)
        if stand(k.quelle, objekt) != k.vorher:
            raise ValidationError(
                {
                    "detail": (
                        "Die Zahlung hat sich seit dem Antrag geändert. Bitte ablehnen und neu "
                        "beantragen."
                    )
                }
            )
        _anwenden(k, objekt, user)
    korrekturmails.korrektur_entschieden(k)
    korrekturmails.mitglied_informieren(k, objekt)
    return k


def _anwenden(k: Zahlungskorrektur, objekt, user) -> None:
    k.folgen = _folgen(k.quelle, objekt, k.aktion, vorschau=False)
    _ausfuehren(k, objekt)
    if k.aktion in ZIEL:
        bestaetigungen.vergessen(k.quelle, k.objekt_id)
    _entschieden(k, KorrekturStatus.GENEHMIGT, user)


def _ausfuehren(k: Zahlungskorrektur, objekt) -> None:
    cotisation = k.quelle == HinweisQuelle.COTISATION
    if k.aktion == KorrekturAktion.TEILZAHLUNG:
        Teilzahlung.objects.filter(pk=k.teilzahlung_id).update(storniert_am=timezone.now())
    elif k.aktion == KorrekturAktion.ANGABEN:
        _angaben(k, objekt, cotisation)
    elif k.aktion == KorrekturAktion.ZURUECKSETZEN:
        if cotisation:
            objekt.date_paiement = None
            objekt.reference_transaction = None  # neue Zahlung, neuer Beleg
            objekt.statut = StatutCotisation.EN_ATTENTE
            objekt.save()
        _teile_anpassen(k)
    else:
        objekt.statut = ZIEL[k.aktion]
        objekt.save()
    if cotisation:
        _protokoll(k, objekt)


def _angaben(k: Zahlungskorrektur, objekt, cotisation: bool) -> None:
    if k.neu_mode:
        objekt.mode_paiement = k.neu_mode
    if k.neu_datum:
        wert = teilzahlungen.zeitpunkt(k.neu_datum)
        if cotisation:
            objekt.date_paiement = wert
        else:
            objekt.date_paiement_confirme = wert
    if k.neu_betrag is not None:
        objekt.montant = k.neu_betrag
    objekt.save()


def _teile_anpassen(k: Zahlungskorrektur) -> None:
    """Nach dem Zurücksetzen ergeben die Teile genau den wirklich erhaltenen Betrag : die
    neuesten Teile entfallen zuerst, ein fehlender Rest kommt als ein Teil dazu."""
    erhalten = k.erhalten or Decimal(0)
    summe = teilzahlungen.bezahlt(k.quelle, k.objekt_id)
    for teil in (
        Teilzahlung.objects.filter(
            quelle=k.quelle, objekt_id=k.objekt_id, storniert_am__isnull=True
        )
        .order_by("-datum", "-created_at")
        .all()
    ):
        if summe <= erhalten:
            break
        teil.storniert_am = timezone.now()
        teil.save(update_fields=["storniert_am"])
        summe -= teil.betrag
    if erhalten > summe:
        Teilzahlung.objects.create(
            quelle=k.quelle,
            objekt_id=k.objekt_id,
            betrag=erhalten - summe,
            datum=k.vorher.get("datum") or timezone.localdate(),
            mode_paiement=k.vorher.get("mode_paiement") or "",
            notiz="Aus Korrektur",
            erfasst_von=k.beantragt_von,
        )


def _protokoll(k: Zahlungskorrektur, objekt) -> None:
    HistoriqueStatutCotisation.objects.create(
        cotisation=objekt,
        ancien_statut=k.vorher["statut"],
        nouveau_statut=objekt.statut,
        motif=f"Korrektur ({k.get_aktion_display()}): {k.begruendung}",
        modifie_par=getattr(k.beantragt_von, "membre", None),
    )

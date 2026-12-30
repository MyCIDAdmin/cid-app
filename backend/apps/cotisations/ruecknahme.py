"""Was eine bestätigte Zahlung ausgelöst hat, wieder zurücknehmen (genehmigte Korrektur).

`zuruecknehmen(..., vorschau=True)` ändert nichts und liefert dieselbe Liste, die danach wirklich
ausgeführt wird : die genehmigende Person sieht sie vorher. Jeder Eintrag : `art` (Text in der
Oberfläche), `name`, `zurueck` (False = schon genutzt, bleibt so).

`ziel` ist der neue Status der Zahlung : „ausstehend“ (die Sache ist wieder offen und wird nach
erneuter Zahlung wiederhergestellt) oder erstattet/storniert (sie ist beendet)."""

from decimal import Decimal

from django.utils import timezone

from apps.adhesions.models import (
    AntragArt,
    AntragStatus,
    EinladungStatus,
    Souscription,
    StatutSouscription,
)
from apps.adhesions.vorteile import alle_vorteile
from apps.evenements.models import StatutInscription
from apps.membres.models import HistoriqueStatutMembre, RaisonChangementStatut, StatutMembre
from apps.membres.services import enregistrer_statut_annuel

from .models import Cotisation, StatutCotisation, TypeArticle

NULL = Decimal("0.00")


def _eintrag(art: str, name: str = "", zurueck: bool = True) -> dict:
    return {"art": art, "name": name, "zurueck": zurueck}


def _name(m) -> str:
    return f"{m.prenom} {m.nom}".strip()


def zuruecknehmen(c: Cotisation, ziel: str, *, vorschau: bool) -> list[dict]:
    if c.type_article == TypeArticle.COTISATION and c.annee:
        return _mitgliedsstatus(c.membre, c.annee, ohne_zahlung=c, vorschau=vorschau)
    if c.type_article == TypeArticle.EVENEMENT:
        return _anmeldungen(c, ziel, vorschau)
    if c.type_article != TypeArticle.ADHESION:
        return []
    folgen = []
    eigene = list(c.souscription_adhesion.select_related("campagne", "offre", "membre"))
    for s in eigene:
        folgen += _mitgliedschaft(s, c, ziel, vorschau)
    if eigene:
        return folgen
    antraege = list(
        c.mitgliedschafts_antraege.filter(status=AntragStatus.ERLEDIGT)
        .select_related("souscription__campagne", "offre", "von_offre", "kind", "erwachsener")
        .order_by("-created_at")
    )
    if not antraege and not c.mitgliedschafts_antraege.exists():
        # Aufnahmegebühr ohne Kampagne.
        annee = c.annee or timezone.localtime(c.date_paiement or c.created_at).year
        return _mitgliedsstatus(c.membre, annee, ohne_zahlung=c, vorschau=vorschau)
    for antrag in antraege:
        # Mehrere Anträge ändern dieselbe Mitgliedschaft : ein gemeinsames Objekt.
        antrag.souscription = antraege[0].souscription
        folgen += _zusatz(antrag, ziel, vorschau)
    return folgen


# --- Mitgliedschaft ---------------------------------------------------------------------------


def _status_nach(ziel: str) -> str:
    return (
        StatutSouscription.EN_ATTENTE_PAIEMENT
        if ziel == StatutCotisation.EN_ATTENTE
        else StatutSouscription.ANNULEE
    )


def _mitgliedschaft(s: Souscription, c: Cotisation, ziel: str, vorschau: bool) -> list[dict]:
    if s.statut != StatutSouscription.PAYEE:
        return []
    folgen = [_eintrag("mitgliedschaft", f"{s.offre.nom} {s.campagne.annee}")]
    if not vorschau:
        s.statut = _status_nach(ziel)
        s.save(update_fields=["statut", "updated_at"])
    folgen += _mitgliedsstatus(
        s.membre, s.campagne.annee, ohne=s, ohne_zahlung=c, vorschau=vorschau
    )
    for weitere in s.familien_souscriptions.filter(statut=StatutSouscription.PAYEE).select_related(
        "membre", "campagne", "offre"
    ):
        folgen += _mitbezahlte(weitere, ziel, vorschau)
    offene = s.erwachsene.filter(
        status__in=(EinladungStatus.EINGELADEN, EinladungStatus.ZUSTIMMUNG_OFFEN)
    )
    for e in offene:
        folgen.append(_eintrag("einladung", f"{e.vorname} {e.nachname}"))
    if not vorschau:
        # Nach erneuter Zahlung verschickt das Signal sie wieder.
        offene.update(status=EinladungStatus.OFFEN)
    return folgen


def _mitbezahlte(s: Souscription, ziel: str, vorschau: bool) -> list[dict]:
    """Mitgliedschaft einer Person, für die die Hauptperson bezahlt hat."""
    if not vorschau:
        s.statut = _status_nach(ziel)
        s.save(update_fields=["statut", "updated_at"])
    return [
        _eintrag("familie_person", _name(s.membre)),
        *_mitgliedsstatus(s.membre, s.campagne.annee, ohne=s, vorschau=vorschau, melden=False),
    ]


def _mitgliedsstatus(
    membre, annee: int, *, ohne=None, ohne_zahlung=None, vorschau: bool, melden: bool = True
) -> list[dict]:
    """Der Jahresstatus aus dieser Zahlung entfällt, sofern ihn keine andere Zahlung trägt."""
    andere = Souscription.objects.filter(
        membre=membre, campagne__annee=annee, statut=StatutSouscription.PAYEE
    ).exclude(pk=getattr(ohne, "pk", None))
    zahlungen = Cotisation.objects.filter(
        membre=membre,
        annee=annee,
        type_article=TypeArticle.COTISATION,
        statut=StatutCotisation.PAYEE,
    ).exclude(pk=getattr(ohne_zahlung, "pk", None))
    eintrag = HistoriqueStatutMembre.objects.filter(
        membre=membre,
        annee=annee,
        statut=StatutMembre.ACTIF,
        raison=RaisonChangementStatut.PAIEMENT_CONFIRME,
    )
    if andere.exists() or zahlungen.exists() or not eintrag.exists():
        return []
    if not vorschau:
        eintrag.delete()
        letzter = membre.historique_statuts.order_by("-annee").first()
        if letzter is None:
            membre.statut = StatutMembre.EN_ATTENTE
        elif letzter.annee >= timezone.localdate().year:
            membre.statut = letzter.statut
        else:
            membre.statut = StatutMembre.INACTIF
        membre.save(update_fields=["statut", "updated_at"])
    return [_eintrag("mitgliedsstatus", str(annee))] if melden else []


def _zusatz(antrag, ziel: str, vorschau: bool) -> list[dict]:
    """Später bezahltes Upgrade oder später bezahlte weitere Person ; die eigene Mitgliedschaft
    bleibt bezahlt."""
    s = antrag.souscription
    if antrag.art == AntragArt.UPGRADE:
        moeglich = antrag.von_offre is not None and s.offre_id == antrag.offre_id
        name = f"{antrag.von_offre.nom if antrag.von_offre else '—'} → {antrag.offre.nom}"
        if moeglich and not vorschau:
            _upgrade_zurueck(s, antrag)
            _antrag_oeffnen(antrag, ziel)
        return [_eintrag("upgrade", name, moeglich)]
    person = antrag.kind or antrag.erwachsener
    if person is None or getattr(person, "anonymisiert", False):
        return [_eintrag("person_unbekannt", antrag.offre.nom, False)]
    name = f"{person.vorname} {person.nachname}"
    angenommen = antrag.erwachsener if antrag.erwachsener_id else None
    if angenommen and angenommen.status == EinladungStatus.ANGENOMMEN and angenommen.membre_id:
        folgen = []
        for sub in Souscription.objects.filter(
            membre_id=angenommen.membre_id, bezahlt_ueber=s, statut=StatutSouscription.PAYEE
        ).select_related("membre", "campagne", "offre"):
            folgen += _mitbezahlte(sub, ziel, vorschau)
        if ziel != StatutCotisation.EN_ATTENTE and not vorschau:
            # Ihr Anteil steckt in ihrer eigenen (jetzt beendeten) Mitgliedschaft, nicht hier.
            s.familien_gesamtpreis -= antrag.betrag
            s.plaetze_erwachsene = max(s.plaetze_erwachsene - 1, 0)
            s.save()
            antrag.erwachsener = None
            antrag.stornieren()
            angenommen.delete()
        return folgen
    if not vorschau:
        _person_zurueck(s, antrag, person, ziel)
    return [_eintrag("person", name)]


def _antrag_oeffnen(antrag, ziel: str) -> None:
    if ziel == StatutCotisation.EN_ATTENTE:
        antrag.status = AntragStatus.ZAHLUNG_OFFEN
        antrag.save()
    else:
        antrag.stornieren()


def _upgrade_zurueck(s: Souscription, antrag) -> None:
    s.offre = antrag.von_offre
    if s.rabais_id:
        s.rabais = antrag.von_offre.rabais.filter(type_rabais=s.rabais.type_rabais).first()
    s.snapshot_avantages = alle_vorteile(antrag.von_offre)
    if s.familien_gesamtpreis is not None:
        s.hauptperson_angebot = antrag.von_offre
        s.haupt_preis_liste = (s.haupt_preis_liste or NULL) - antrag.betrag
        s.haupt_preis_anteil = (s.haupt_preis_anteil or NULL) - antrag.betrag
        s.familien_gesamtpreis -= antrag.betrag
    s.prix_paye -= antrag.betrag
    s.save()


def _person_zurueck(s: Souscription, antrag, person, ziel: str) -> None:
    antrag.vorname, antrag.nachname = person.vorname, person.nachname
    antrag.beziehung = person.beziehung
    if antrag.art == AntragArt.KIND:
        antrag.geburtsjahr = person.geburtsjahr
        antrag.einwilligung_am = person.einwilligung_am
        antrag.einwilligung_von = person.einwilligung_von
        antrag.einwilligung_version = person.einwilligung_version
        s.plaetze_kinder = max(s.plaetze_kinder - 1, 0)
    else:
        antrag.email = person.email
        s.plaetze_erwachsene = max(s.plaetze_erwachsene - 1, 0)
    s.familien_gesamtpreis -= antrag.betrag
    s.prix_paye -= antrag.betrag
    antrag.kind = antrag.erwachsener = None
    _antrag_oeffnen(antrag, ziel)
    person.delete()
    s.save()


def wiederherstellen(c: Cotisation) -> None:
    """Nach erneuter Zahlung : die über diese Zahlung mitbezahlten Personen wieder freischalten."""
    haupt = list(c.souscription_adhesion.all())
    subs = Souscription.objects.filter(statut=StatutSouscription.EN_ATTENTE_PAIEMENT)
    if haupt:
        subs = subs.filter(bezahlt_ueber__in=haupt)
    else:
        personen = c.mitgliedschafts_antraege.filter(
            status=AntragStatus.ERLEDIGT, erwachsener__membre__isnull=False
        )
        subs = subs.filter(
            bezahlt_ueber__in=personen.values("souscription"),
            membre__in=personen.values("erwachsener__membre"),
        )
    for s in subs.select_related("membre", "campagne"):
        s.statut = StatutSouscription.PAYEE
        s.save(update_fields=["statut", "updated_at"])
        enregistrer_statut_annuel(
            s.membre,
            s.campagne.annee,
            StatutMembre.ACTIF,
            RaisonChangementStatut.PAIEMENT_CONFIRME,
            date_effet=c.date_paiement,
        )


# --- Veranstaltung ----------------------------------------------------------------------------


def _anmeldungen(c: Cotisation, ziel: str, vorschau: bool) -> list[dict]:
    from apps.evenements.services import warteliste_nachruecken

    folgen = []
    for i in c.inscription_evenement.select_related("evenement"):
        if i.statut != StatutInscription.CONFIRMEE:
            continue
        if i.einlaesse.filter(zurueckgenommen=False).exists():
            folgen.append(_eintrag("anmeldung_genutzt", i.evenement.titre, False))
            continue
        folgen.append(_eintrag("anmeldung", i.evenement.titre))
        if vorschau:
            continue
        i.statut = (
            StatutInscription.EN_ATTENTE_PAIEMENT
            if ziel == StatutCotisation.EN_ATTENTE
            else StatutInscription.ANNULEE
        )
        i.zahlungsfrist_bis = None
        # Das Ticket wird über das Signal ungültig (apps.eintritt).
        i.save(update_fields=["statut", "zahlungsfrist_bis", "updated_at"])
        if i.statut == StatutInscription.ANNULEE:
            warteliste_nachruecken(i.evenement_id)
    return folgen

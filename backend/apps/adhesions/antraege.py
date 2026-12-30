"""Upgrade und weitere Personen während einer laufenden Mitgliedschaft (Ghazi, 28.12.2026).

Eine bezahlte Souscription bleibt unveränderlich, bis Geld dazukommt : jeder Wunsch ist ein
eigener ``MitgliedschaftsAntrag`` mit eigenem Betrag. Erst wenn dessen Zahlung bestätigt ist,
wird er übernommen (neues Angebot, Kind mit Junior-Karte, Einladung einer erwachsenen Person).

Regeln
- Je Angebot einstellbar : ``upgrade_moeglich``, ``fuer_weitere_personen``, ``buero_zustimmung``.
- Upgrade kostet nur die Differenz. Ein Rabatt derselben Art (z. B. Studierende) wird übernommen,
  sein Nachweis wurde schon geprüft.
- Ist die eigene Mitgliedschaft noch unbezahlt, kommen weitere Personen auf dieselbe Rechnung
  (siehe services.synchroniser_cotisation), sonst gibt es eine eigene Rechnung.
- Preise rechnet immer der Server.
"""

from decimal import Decimal

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.cotisations.auftragsmails import bestaetige_auftrag
from apps.cotisations.models import Cotisation, StatutCotisation, TypeArticle

from . import familie, mails
from .models import (
    AntragArt,
    AntragStatus,
    FamilienErwachsener,
    FamilienKind,
    MitgliedschaftsAntrag,
    OffreAdhesion,
    Souscription,
    StatutCampagne,
    StatutSouscription,
)
from .services import cotisation_offen, synchroniser_cotisation
from .vorteile import alle_vorteile

NULL = Decimal("0.00")
#: Eigener Text im Formular (adhesions.json, erweitern.einwilligung) : bei Änderung hochzählen.
EINWILLIGUNG_VERSION = "2026-12-v1"
MAX_PERSONEN = 10
VOLLJAEHRIG = 18

_PERSONEN_ERLAUBT = (
    StatutSouscription.EN_ATTENTE_JUSTIFICATIF,
    StatutSouscription.EN_ATTENTE_PAIEMENT,
    StatutSouscription.PAYEE,
)


# --- Was ist möglich ? ------------------------------------------------------------------------


def _kampagne_offen(s: Souscription) -> bool:
    c = s.campagne
    return c.statut == StatutCampagne.PUBLIEE and c.date_fin >= timezone.localdate()


def _angebote(s: Souscription) -> list[OffreAdhesion]:
    return list(
        OffreAdhesion.objects.filter(
            campagne_id=s.campagne_id, visible=True, ist_familienpaket=False
        )
        .prefetch_related("rabais")
        .order_by("prix_plein", "nom")
    )


def eigener_beitrag(s: Souscription) -> Decimal:
    """Was für die eigene Mitgliedschaft (ohne weitere Personen) schon gezahlt ist. Wer über das
    Paket einer anderen Person bezahlt ist, wird mit dem Listenpreis seines Angebots gerechnet."""
    if s.bezahlt_ueber_id:
        return s.offre.prix_plein
    if s.familien_gesamtpreis is not None:
        return s.haupt_preis_anteil or NULL
    return s.prix_paye


def upgrade_preis(s: Souscription, ziel: OffreAdhesion):
    """(Aufpreis, übernommener Rabatt)."""
    rabais = None
    if s.rabais_id:
        rabais = next((r for r in ziel.rabais.all() if r.type_rabais == s.rabais.type_rabais), None)
    neu = rabais.calculer_prix(ziel.prix_plein) if rabais else ziel.prix_plein
    return neu - eigener_beitrag(s), rabais


def moegliche_upgrades(s: Souscription, angebote=None) -> list[tuple]:
    if s.statut != StatutSouscription.PAYEE or s.offre.ist_familienpaket or not _kampagne_offen(s):
        return []
    ergebnis = []
    for ziel in angebote if angebote is not None else _angebote(s):
        if (
            not ziel.upgrade_moeglich
            or ziel.pk == s.offre_id
            or ziel.prix_plein <= s.offre.prix_plein
            or not ziel.eligible_pour_age(s.membre.age)
        ):
            continue
        aufpreis, rabais = upgrade_preis(s, ziel)
        if aufpreis > 0:
            ergebnis.append((ziel, aufpreis, rabais))
    return ergebnis


def angebote_fuer_personen(s: Souscription, angebote=None) -> list[OffreAdhesion]:
    if s.statut not in _PERSONEN_ERLAUBT or not _kampagne_offen(s):
        return []
    alle = angebote if angebote is not None else _angebote(s)
    return [o for o in alle if o.fuer_weitere_personen]


# --- Stellen ----------------------------------------------------------------------------------


def _gesperrt(s: Souscription) -> Souscription:
    return (
        Souscription.objects.select_for_update(of=("self",))
        .select_related("offre", "campagne", "membre", "rabais", "cotisation")
        .get(pk=s.pk)
    )


def _status(offre: OffreAdhesion) -> str:
    return AntragStatus.BEANTRAGT if offre.buero_zustimmung else AntragStatus.ZAHLUNG_OFFEN


def _offene(s: Souscription):
    return s.antraege.filter(status__in=AntragStatus.offene())


def upgrade_beantragen(s: Souscription, offre_id) -> MitgliedschaftsAntrag:
    with transaction.atomic():
        s = _gesperrt(s)
        treffer = next(
            (u for u in moegliche_upgrades(s) if str(u[0].pk) == str(offre_id)),
            None,
        )
        if treffer is None:
            raise ValidationError({"offre": "Ein Upgrade auf dieses Angebot ist nicht möglich."})
        if _offene(s).filter(art=AntragArt.UPGRADE).exists():
            raise ValidationError({"detail": "Es gibt schon einen offenen Upgrade-Antrag."})
        ziel, aufpreis, rabais = treffer
        antrag = MitgliedschaftsAntrag.objects.create(
            souscription=s,
            art=AntragArt.UPGRADE,
            offre=ziel,
            von_offre=s.offre,
            rabais=rabais,
            betrag=aufpreis,
            status=_status(ziel),
        )
        _nach_dem_stellen(s, [antrag])
    return antrag


def personen_beantragen(s: Souscription, personen, user) -> list[MitgliedschaftsAntrag]:
    if not isinstance(personen, list) or not personen:
        raise ValidationError({"personen": "Bitte mindestens eine Person eintragen."})
    if len(personen) > MAX_PERSONEN:
        raise ValidationError({"personen": f"Höchstens {MAX_PERSONEN} Personen auf einmal."})
    with transaction.atomic():
        s = _gesperrt(s)
        erlaubt = {str(o.pk): o for o in angebote_fuer_personen(s)}
        antraege = []
        for nr, daten in enumerate(personen, start=1):
            if not isinstance(daten, dict):
                raise ValidationError({"personen": f"Person {nr}: Objekt erwartet."})
            offre = erlaubt.get(str(daten.get("offre")))
            if offre is None:
                raise ValidationError({"offre": f"Person {nr}: Dieses Angebot ist nicht wählbar."})
            if daten.get("art") == AntragArt.KIND:
                felder = _kind(s, offre, daten, nr, user)
            elif daten.get("art") == AntragArt.ERWACHSENER:
                felder = _erwachsener(s, offre, daten, nr, user)
            else:
                raise ValidationError({"personen": f"Person {nr}: Kind oder Erwachsener?"})
            # Einzeln anlegen : so sieht die Prüfung auf Doppelte auch die vorherigen Personen.
            antraege.append(
                MitgliedschaftsAntrag.objects.create(
                    souscription=s,
                    offre=offre,
                    betrag=offre.prix_plein,
                    status=_status(offre),
                    **felder,
                )
            )
        _nach_dem_stellen(s, antraege)
    return antraege


def _kind(s: Souscription, offre: OffreAdhesion, daten, nr: int, user) -> dict:
    kind = familie._kind_pruefen(daten, nr, s.campagne)
    if not offre.eligible_pour_age(s.campagne.annee - kind["geburtsjahr"]):
        raise ValidationError(
            {"kinder": f"Kind {nr}: „{offre.nom}“ passt nicht zum Alter des Kindes."}
        )
    gleich = {
        "vorname__iexact": kind["vorname"],
        "nachname__iexact": kind["nachname"],
        "geburtsjahr": kind["geburtsjahr"],
    }
    if s.kinder.filter(**gleich).exists() or _offene(s).filter(**gleich).exists():
        raise ValidationError({"kinder": f"Kind {nr}: {kind['vorname']} ist schon angemeldet."})
    return {
        "art": AntragArt.KIND,
        **kind,
        "einwilligung_am": timezone.now(),
        "einwilligung_von": user,
        "einwilligung_version": EINWILLIGUNG_VERSION,
    }


def _erwachsener(s: Souscription, offre: OffreAdhesion, daten, nr: int, user) -> dict:
    person = familie._erwachsener_pruefen(daten, nr)
    if offre.condition_age_max is not None and offre.condition_age_max < VOLLJAEHRIG:
        raise ValidationError({"erwachsene": f"Person {nr}: „{offre.nom}“ ist nur für Kinder."})
    email = person["email"]
    eigene = {(s.membre.email or "").lower(), (getattr(user, "email", "") or "").lower()}
    if (
        email in eigene
        or s.erwachsene.filter(email__iexact=email).exists()
        or _offene(s).filter(email__iexact=email).exists()
    ):
        raise ValidationError({"erwachsene": "Jede E-Mail-Adresse darf nur einmal vorkommen."})
    return {"art": AntragArt.ERWACHSENER, **person}


def _nach_dem_stellen(s: Souscription, antraege: list[MitgliedschaftsAntrag]) -> None:
    rechnung_stellen(s, [a for a in antraege if a.status == AntragStatus.ZAHLUNG_OFFEN])
    zu_pruefen = [a for a in antraege if a.status == AntragStatus.BEANTRAGT]
    if zu_pruefen:
        transaction.on_commit(lambda: mails.antraege_an_buero(s, zu_pruefen))


# --- Rechnung ---------------------------------------------------------------------------------


def _libelle(s: Souscription, antraege) -> str:
    """Bewusst ohne Namen : die Zahlung bleibt länger gespeichert als die Personendaten."""
    if antraege[0].art == AntragArt.UPGRADE:
        a = antraege[0]
        text = f"{a.von_offre.nom if a.von_offre else '—'} → {a.offre.nom}"
    else:
        text = f"+ {', '.join(a.offre.nom for a in antraege)}"
    return f"Adhésion {s.campagne.nom} — {text}"[: Cotisation._meta.get_field("libelle").max_length]


def rechnung_stellen(s: Souscription, antraege: list[MitgliedschaftsAntrag]) -> None:
    if not antraege:
        return
    if s.statut != StatutSouscription.PAYEE:
        synchroniser_cotisation(s)
        return
    summe = sum((a.betrag for a in antraege), NULL)
    if summe <= 0:
        for a in antraege:
            _uebernehmen(a)
        return
    cotisation = Cotisation.objects.create(
        membre=s.membre,
        type_article=TypeArticle.ADHESION,
        libelle=_libelle(s, antraege),
        montant=summe,
        statut=StatutCotisation.EN_ATTENTE,
    )
    MitgliedschaftsAntrag.objects.filter(pk__in=[a.pk for a in antraege]).update(
        cotisation=cotisation
    )
    for a in antraege:
        a.cotisation = cotisation
    bestaetige_auftrag(cotisation)


def ohne_rechnung_nachholen(s: Souscription) -> None:
    """Nach einem Import : die Mitgliedschaft gilt als bezahlt, die weiteren Personen nicht."""
    offen = list(s.antraege.filter(status=AntragStatus.ZAHLUNG_OFFEN).select_related("offre"))
    offen = [a for a in offen if a.cotisation_id is None or a.cotisation_id == s.cotisation_id]
    if offen:
        rechnung_stellen(s, offen)


# --- Büro und Rücknahme -----------------------------------------------------------------------


def entscheiden(antrag: MitgliedschaftsAntrag, *, zustimmen: bool, grund: str, von) -> None:
    with transaction.atomic():
        s = _gesperrt(antrag.souscription)
        antrag = MitgliedschaftsAntrag.objects.select_for_update().get(pk=antrag.pk)
        if antrag.status != AntragStatus.BEANTRAGT:
            raise ValidationError({"detail": "Dieser Antrag wurde schon bearbeitet."})
        if not zustimmen and not grund.strip():
            raise ValidationError({"grund": "Bitte einen Grund angeben."})
        antrag.status = AntragStatus.ZAHLUNG_OFFEN if zustimmen else AntragStatus.ABGELEHNT
        antrag.ablehnungsgrund = "" if zustimmen else grund.strip()[:500]
        antrag.entschieden_von = von
        antrag.entschieden_am = timezone.now()
        antrag.save()
        if zustimmen:
            rechnung_stellen(s, [antrag])
        transaction.on_commit(lambda: mails.antrag_entschieden(antrag))


def zurueckziehen(antrag: MitgliedschaftsAntrag) -> None:
    with transaction.atomic():
        s = _gesperrt(antrag.souscription)
        antrag = (
            MitgliedschaftsAntrag.objects.select_for_update(of=("self",))
            .select_related("cotisation")
            .get(pk=antrag.pk)
        )
        if antrag.status not in AntragStatus.offene():
            raise ValidationError({"detail": "Dieser Antrag ist schon abgeschlossen."})
        cotisation = antrag.cotisation
        antrag.stornieren()
        if s.statut != StatutSouscription.PAYEE:
            synchroniser_cotisation(s)
        elif cotisation is not None and cotisation_offen(cotisation):
            rest = list(
                cotisation.mitgliedschafts_antraege.filter(
                    status=AntragStatus.ZAHLUNG_OFFEN
                ).select_related("offre", "von_offre")
            )
            if rest:
                cotisation.montant = sum((a.betrag for a in rest), NULL)
                cotisation.libelle = _libelle(s, rest)
            else:
                cotisation.statut = StatutCotisation.ANNULEE
            cotisation.save(update_fields=["montant", "libelle", "statut", "updated_at"])
            if rest:
                bestaetige_auftrag(cotisation)


# --- Nach der Zahlung -------------------------------------------------------------------------


def nach_zahlung(cotisation: Cotisation) -> None:
    """Aufgerufen, sobald die Zahlung bestätigt ist (wiederholbar ohne Wirkung)."""
    for antrag in cotisation.mitgliedschafts_antraege.filter(status=AntragStatus.ZAHLUNG_OFFEN):
        _uebernehmen(antrag)


def _uebernehmen(antrag: MitgliedschaftsAntrag) -> None:
    with transaction.atomic():
        s = _gesperrt(antrag.souscription)
        antrag = (
            MitgliedschaftsAntrag.objects.select_for_update(of=("self",))
            .select_related("offre", "rabais", "einwilligung_von")
            .get(pk=antrag.pk)
        )
        if antrag.status != AntragStatus.ZAHLUNG_OFFEN or s.statut != StatutSouscription.PAYEE:
            return
        if antrag.art == AntragArt.UPGRADE:
            _upgrade_uebernehmen(s, antrag)
        else:
            _person_uebernehmen(s, antrag)
        # Die Namen stehen jetzt bei der Person selbst ; hier werden sie nicht mehr gebraucht.
        antrag.abschliessen()


def _upgrade_uebernehmen(s: Souscription, antrag: MitgliedschaftsAntrag) -> None:
    s.offre = antrag.offre
    s.rabais = antrag.rabais
    s.snapshot_avantages = alle_vorteile(antrag.offre)
    if s.familien_gesamtpreis is not None:
        s.hauptperson_angebot = antrag.offre
        s.haupt_preis_liste = (s.haupt_preis_liste or NULL) + antrag.betrag
        s.haupt_preis_anteil = (s.haupt_preis_anteil or NULL) + antrag.betrag
        s.familien_gesamtpreis += antrag.betrag
    s.prix_paye += antrag.betrag
    s.save()


def _person_uebernehmen(s: Souscription, antrag: MitgliedschaftsAntrag) -> None:
    if s.familien_gesamtpreis is None:
        # Ab jetzt zahlt diese Mitgliedschaft für mehrere : gleiche Aufteilung wie beim
        # Familienpaket, nur ohne Familienrabatt.
        s.familien_gesamtpreis = s.prix_paye
        s.haupt_preis_liste = s.haupt_preis_anteil = s.prix_paye
        s.hauptperson_angebot = s.offre
    person = {
        "souscription": s,
        "vorname": antrag.vorname,
        "nachname": antrag.nachname,
        "beziehung": antrag.beziehung,
        "angebot": antrag.offre,
        "preis_liste": antrag.betrag,
        "preis_anteil": antrag.betrag,
    }
    if antrag.art == AntragArt.KIND:
        antrag.kind = FamilienKind.objects.create(
            **person,
            geburtsjahr=antrag.geburtsjahr,
            kartennummer=_naechste_kartennummer(s),
            einwilligung_am=antrag.einwilligung_am,
            einwilligung_von=antrag.einwilligung_von,
            einwilligung_version=antrag.einwilligung_version,
        )
        s.plaetze_kinder += 1
    else:
        # Die Einladung verschickt signals.einladungen_nach_zahlung beim Speichern.
        antrag.erwachsener = FamilienErwachsener.objects.create(**person, email=antrag.email)
        s.plaetze_erwachsene += 1
    s.familien_gesamtpreis += antrag.betrag
    s.prix_paye += antrag.betrag
    s.save()


def _naechste_kartennummer(s: Souscription) -> str:
    praefix = f"{s.membre.numero_membre}-J"
    vergeben = [
        int(nr.removeprefix(praefix))
        for nr in s.kinder.values_list("kartennummer", flat=True)
        if nr.startswith(praefix) and nr.removeprefix(praefix).isdigit()
    ]
    return f"{praefix}{max([s.plaetze_kinder, *vergeben], default=0) + 1}"

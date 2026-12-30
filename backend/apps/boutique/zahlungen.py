"""Zahlung einer Bestellung bestätigen oder (nach genehmigter Korrektur) zurücknehmen."""

from django.db.models import Q
from django.utils import timezone

from .models import BonAchat, Commande, StatutBonAchat, StatutCommande

#: Schon beim Mitglied : der Lieferstatus bleibt, auch wenn die Zahlung wieder offen ist.
VERSCHICKT = (StatutCommande.EXPEDIEE, StatutCommande.LIVREE)


def _wieder_geoeffnet():
    """Bestellungen, deren Zahlung über eine genehmigte Korrektur zurückgesetzt wurde. Alte
    verschickte Bestellungen ohne Zahlungsdatum gelten damit nicht plötzlich als offen."""
    from apps.cotisations.models import KorrekturAktion, KorrekturStatus, Zahlungskorrektur

    return Zahlungskorrektur.objects.filter(
        quelle="commande", status=KorrekturStatus.GENEHMIGT, aktion=KorrekturAktion.ZURUECKSETZEN
    ).values("objekt_id")


def offene_bestellungen():
    return Commande.objects.filter(date_paiement_confirme__isnull=True).filter(
        Q(statut=StatutCommande.EN_ATTENTE) | Q(statut__in=VERSCHICKT, pk__in=_wieder_geoeffnet())
    )


def zahlung_offen(commande: Commande) -> bool:
    return offene_bestellungen().filter(pk=commande.pk).exists()


def bestaetige_bestellung(commande: Commande, *, datum=None, mode="", von=None) -> None:
    from apps.cotisations import bestaetigungen
    from apps.cotisations.teilzahlungen import zeitpunkt

    from .notifications import beleg_nach_zahlung
    from .views import _generer_bons_achat

    commande.mode_paiement = mode or commande.mode_paiement
    commande.date_paiement_confirme = zeitpunkt(datum)
    commande.paiement_confirme_par = getattr(von, "membre", None)
    if commande.statut == StatutCommande.EN_ATTENTE:
        commande.statut = StatutCommande.CONFIRMEE
    commande.save(
        update_fields=[
            "mode_paiement",
            "date_paiement_confirme",
            "paiement_confirme_par",
            "statut",
        ]
    )
    bestaetigungen.merken("commande", commande.pk, von)
    beleg_nach_zahlung(commande)
    # Nach einer Korrektur können noch (teilweise eingelöste) Gutscheine bestehen.
    if not BonAchat.objects.filter(commande_origine=commande, statut=StatutBonAchat.ACTIF).exists():
        _generer_bons_achat(commande)


def zahlung_zuruecknehmen(commande: Commande, *, vorschau: bool) -> list[dict]:
    folgen = []
    if commande.statut in VERSCHICKT:
        folgen.append(
            {"art": "bestellung_verschickt", "name": commande.numero_commande, "zurueck": False}
        )
    else:
        folgen.append({"art": "bestellung", "name": commande.numero_commande, "zurueck": True})
    for bon in BonAchat.objects.filter(commande_origine=commande, statut=StatutBonAchat.ACTIF):
        unbenutzt = bon.solde >= bon.montant_initial
        folgen.append(
            {
                "art": "gutschein" if unbenutzt else "gutschein_genutzt",
                "name": f"{bon.montant_initial:.2f} €".replace(".", ","),
                "zurueck": unbenutzt,
            }
        )
        if unbenutzt and not vorschau:
            bon.solde = 0
            bon.statut = StatutBonAchat.EPUISE
            bon.save(update_fields=["solde", "statut", "updated_at"])
    if vorschau:
        return folgen
    if commande.statut not in VERSCHICKT:
        commande.statut = StatutCommande.EN_ATTENTE
    commande.date_paiement_confirme = None
    commande.paiement_confirme_par = None
    commande.reference_paiement = ""
    # Die alte Zahlungsfrist ist vorbei ; sonst würde die Bestellung sofort storniert.
    commande.zahlung_bis = None
    commande.updated_at = timezone.now()
    commande.save()
    return folgen

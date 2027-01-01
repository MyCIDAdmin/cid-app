"""Regeln des Tresors : wer hinein darf, was protokolliert und was gemeldet wird."""

import hashlib
import hmac
from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import APIException, ValidationError

from apps.accounts.models import Role, User
from apps.accounts.netz import client_ip
from apps.accounts.services import log_audit_event
from apps.notifications.email_cid import mail_de_fr
from apps.notifications.models import TypeNotification
from apps.notifications.services import notifier

from .models import Tresor, TresorEintrag, TresorLesung, TresorVerlauf, TresorZugang

LINK = "/admin/tresor"
VERLAUF_MAX = 10
PAPIERKORB_TAGE = 30
ABLAUF_TAGE = (30, 7)
CODE_PRUEFEN_TAGE = 180
KOPIE_TAGE = 7  # so lange darf die Notfallkopie nach einer Änderung veraltet sein


class Veraltet(APIException):
    status_code = 409
    default_code = "veraltet"
    default_detail = (
        "Inzwischen hat jemand anderes etwas geändert. Bitte neu laden. / "
        "Quelqu'un a modifié les données entre-temps. Veuillez recharger."
    )


def zugaenge_aktiv():
    """Freigeschaltet und weiterhin App-Administrator mit aktivem Konto."""
    return TresorZugang.objects.exclude(tresor_schluessel="").filter(
        user__is_active=True, user__role=Role.SUPER_ADMIN
    )


def hat_zugang(user) -> bool:
    return zugaenge_aktiv().filter(user=user).exists()


def protokoll(request, aktion: str, **details) -> None:
    log_audit_event(
        f"tresor_{aktion}",
        user=request.user,
        ip_address=client_ip(request),
        user_agent=request.META.get("HTTP_USER_AGENT", ""),
        **details,
    )


def melden(de: tuple[str, str], fr: tuple[str, str], *, ohne=None, alle_admins=False) -> None:
    """Glocke und E-Mail an alle Berechtigten ; in der E-Mail stehen nie Titel von Einträgen."""
    empfaenger = User.objects.filter(role=Role.SUPER_ADMIN, is_active=True)
    if not alle_admins:
        empfaenger = empfaenger.filter(pk__in=zugaenge_aktiv().values("user"))
    for user in empfaenger.exclude(pk=getattr(ohne, "pk", None)):
        titel, text = fr if user.langue_preferee == "fr" else de
        notifier(user, TypeNotification.TRESOR, titre=titel, message=text, lien=LINK)
        mail_de_fr(user.email, (de[0], [de[1]]), (fr[0], [fr[1]]), lien=_url(LINK))


def _url(pfad: str) -> str:
    from django.conf import settings

    return f"{settings.FRONTEND_URL.rstrip('/')}{pfad}"


def gelesen(user, eintraege) -> None:
    jetzt = timezone.now()
    TresorLesung.objects.bulk_create(
        [TresorLesung(user=user, eintrag=e, zuletzt=jetzt) for e in eintraege],
        update_conflicts=True,
        unique_fields=["eintrag", "user"],
        update_fields=["zuletzt"],
    )


def bekannte_eintraege(user) -> list[TresorEintrag]:
    """Einträge, deren heutiges Passwort die Person gesehen hat."""
    bekannt = []
    for lesung in TresorLesung.objects.filter(
        user=user, eintrag__geloescht_am__isnull=True
    ).select_related("eintrag"):
        e = lesung.eintrag
        if e.passwort_geaendert_am and lesung.zuletzt >= e.passwort_geaendert_am:
            bekannt.append(e)
    return bekannt


def nachweis_gueltig(tresor: Tresor, nachweis: str) -> bool:
    eigener = hashlib.sha256(bytes.fromhex(nachweis)).hexdigest()
    return hmac.compare_digest(eigener, tresor.notfall_hash)


def tresor_gesperrt(version: int | None = None) -> Tresor:
    """Zeile sperren (in einer Transaktion) : Schreiben und Schlüsselwechsel schließen sich aus."""
    tresor = Tresor.objects.select_for_update().filter(pk=1).first()
    if tresor is None:
        raise ValidationError("Der Tresor ist noch nicht eingerichtet / Coffre non configuré.")
    if version is not None and tresor.version != version:
        raise Veraltet()
    return tresor


def geaendert(tresor: Tresor) -> None:
    tresor.inhalt_geaendert_am = timezone.now()
    tresor.save(update_fields=["inhalt_geaendert_am"])


@transaction.atomic
def rotieren(daten: dict) -> TresorZugang | None:
    """Neuer Tresorschlüssel : alle Inhalte und Zugänge auf einmal oder gar nicht."""
    tresor = tresor_gesperrt(daten["version"])
    entfernt = None
    if daten["entfernt"]:
        entfernt = TresorZugang.objects.select_related("user").filter(pk=daten["entfernt"]).first()
        if entfernt is None:
            raise Veraltet()
    bleiben = {
        z.pk: z
        for z in TresorZugang.objects.select_for_update().exclude(tresor_schluessel="")
        if z.pk != getattr(entfernt, "pk", None)
    }
    eintraege = {e.pk: e for e in TresorEintrag.objects.select_for_update()}
    verlauf = {v.pk: v for v in TresorVerlauf.objects.select_for_update()}
    neu_z = {z["id"]: z["tresor_schluessel"] for z in daten["zugaenge"]}
    neu_e = {e["id"]: e for e in daten["eintraege"]}
    neu_v = {v["id"]: v["inhalt"] for v in daten["verlauf"]}
    # Fehlt etwas, wäre es mit dem neuen Schlüssel für immer unlesbar.
    if set(neu_z) != set(bleiben) or set(neu_e) != set(eintraege) or set(neu_v) != set(verlauf):
        raise Veraltet()
    for pk, e in eintraege.items():
        if neu_e[pk]["revision"] != e.revision:
            raise Veraltet()
        e.inhalt = neu_e[pk]["inhalt"]
    for pk, v in verlauf.items():
        v.inhalt = neu_v[pk]
    for pk, z in bleiben.items():
        z.tresor_schluessel = neu_z[pk]
    TresorEintrag.objects.bulk_update(eintraege.values(), ["inhalt"])
    TresorVerlauf.objects.bulk_update(verlauf.values(), ["inhalt"])
    TresorZugang.objects.bulk_update(bleiben.values(), ["tresor_schluessel"])
    if entfernt:
        entfernt.delete()
    jetzt = timezone.now()
    tresor.version += 1
    tresor.notfall_schluessel = daten["notfall_schluessel"]
    tresor.notfall_hash = daten["notfall_hash"]
    tresor.code_ort = daten["code_ort"]
    tresor.code_geprueft_am = jetzt
    tresor.notfallkopie_am = None  # alte Kopien gehören zum alten Code
    tresor.inhalt_geaendert_am = jetzt
    tresor.save()
    return entfernt


def taeglich() -> dict:
    """Papierkorb leeren, an Ablaufdaten, Notfallkopie und Aufbewahrung des Codes erinnern."""
    jetzt, heute = timezone.now(), timezone.localdate()
    alt = TresorEintrag.objects.filter(geloescht_am__lt=jetzt - timedelta(days=PAPIERKORB_TAGE))
    papierkorb = alt.count()
    alt.delete()

    faellig = []
    for e in TresorEintrag.objects.filter(
        geloescht_am__isnull=True,
        ablauf_am__range=(heute, heute + timedelta(days=max(ABLAUF_TAGE))),
    ):
        stufe = min(t for t in ABLAUF_TAGE if (e.ablauf_am - heute).days <= t)
        marke = f"{e.ablauf_am}:{stufe}"
        if e.erinnert_fuer != marke:
            TresorEintrag.objects.filter(pk=e.pk).update(erinnert_fuer=marke)
            faellig.append(e)
    if faellig:
        melden(
            (
                "Zugänge im Tresor laufen bald ab",
                f"{len(faellig)} Einträge laufen in den nächsten 30 Tagen ab. "
                "Bitte im Tresor ansehen und verlängern.",
            ),
            (
                "Des accès du coffre arrivent à échéance",
                f"{len(faellig)} éléments expirent dans les 30 prochains jours. "
                "Merci de les vérifier dans le coffre.",
            ),
        )

    tresor = Tresor.objects.filter(pk=1).first()
    hinweis = False
    if tresor and (tresor.erinnert_am is None or tresor.erinnert_am < jetzt - timedelta(days=14)):
        kopie_alt = kopie_veraltet(tresor) and tresor.inhalt_geaendert_am < jetzt - timedelta(
            days=KOPIE_TAGE
        )
        code_alt = tresor.code_geprueft_am < jetzt - timedelta(days=CODE_PRUEFEN_TAGE)
        if kopie_alt or code_alt:
            hinweis = True
            melden(
                (
                    "Notfallzugang zum Tresor prüfen",
                    "Die Notfallkopie ist veraltet oder der Aufbewahrungsort des Codes wurde seit "
                    "einem halben Jahr nicht geprüft. Beides geht im Tresor unter „Notfall“.",
                ),
                (
                    "Vérifier l'accès de secours au coffre",
                    "La copie de secours n'est plus à jour ou l'emplacement du code n'a pas été "
                    "vérifié depuis six mois. Tout se fait dans le coffre, onglet « Secours ».",
                ),
            )
            Tresor.objects.filter(pk=1).update(erinnert_am=jetzt)
    return {"papierkorb": papierkorb, "ablauf": len(faellig), "hinweis": hinweis}


def kopie_veraltet(tresor: Tresor) -> bool:
    return tresor.notfallkopie_am is None or tresor.notfallkopie_am < tresor.inhalt_geaendert_am

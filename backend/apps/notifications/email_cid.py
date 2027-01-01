"""
E-Mail im CID-Layout — Demande utilisateur du 2026-10-06 (point 5) : "Die Email Benachrichtigung
schöner gestalten mit CID Logo und auf Deutsch, Französisch und Arabisch in einer Mail
schreiben. Die Hauptsprache ist aber Deutsch".

Seit dem 29.12.2026 (Wunsch Ghazi) : jede Mail genau zweisprachig, DE (principal, mis en avant) →
FR. Arabische Fassungen, die einzelne Module noch liefern, werden nicht mehr versendet. Einzige
Stelle zum Ändern : `ORDRE`. Einfache Mails : `mail_de_fr`.
Une seule mail multipart (texte brut + HTML). Logo = image déjà servie par le frontend
(`/brand/logo-cid-couleur.png`) avec `alt=""` : si un client de messagerie ou Brevo ne la charge
pas (voir apps.boutique.emails pour l'historique des échecs de logo en production), l'en-tête reste
net grâce au nom en texte à côté — jamais d'icône d'image cassée avec texte alternatif.

Usage :
    envoyer_email_cid(
        sujet="Neues Event: …",             # sujet (langue principale, FR en suffixe auto)
        destinataire=user.email,
        textes={"de": Texte(titre=…, paragraphes=[…], details=[(label, valeur)], cta="Öffnen"),
                "fr": Texte(…)},
        lien="/evenements?evenement=…",     # chemin relatif au frontend, optionnel
    )
Les langues manquantes sont simplement omises (DE est obligatoire).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from urllib.parse import urlparse

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils.html import strip_tags

from .anlaesse import zaehlen

ORDRE = ("de", "fr")
BETREFF_MAX = 160
LANGUE_LABEL = {"de": "Deutsch", "fr": "Français"}


@dataclass
class Texte:
    titre: str
    paragraphes: list[str] = field(default_factory=list)
    details: list[tuple[str, str]] = field(default_factory=list)
    cta: str = ""
    html: str = ""  # bereinigtes HTML (z. B. Bekanntmachungen); ersetzt dann die Absätze


def _bloc(langue: str, texte: Texte) -> dict:
    return {
        "langue_label": LANGUE_LABEL[langue],
        "titre": texte.titre,
        "paragraphes": texte.paragraphes,
        "details": texte.details,
        "cta_label": texte.cta,
        "html": texte.html,
    }


def construire_email_cid(
    *, sujet: str, textes: dict[str, Texte], lien: str = "", fusszeile: str = ""
) -> tuple[str, str]:
    """Retourne (corps texte brut, corps HTML)."""
    if "de" not in textes:
        raise ValueError("Le texte allemand (langue principale) est obligatoire.")
    base = settings.FRONTEND_URL.rstrip("/")
    cta_url = lien if lien.startswith("http") else f"{base}{lien}" if lien else ""
    blocs = [_bloc(lg, textes[lg]) for lg in ORDRE if lg in textes]
    html = render_to_string(
        "notifications/email_cid.html",
        {
            "sujet": sujet,
            "preheader": textes["de"].titre,
            "blocs": blocs,
            "cta_url": cta_url,
            "logo_url": f"{base}/brand/logo-cid-couleur.png",
            "site_url": base,
            "site_host": urlparse(base).netloc or base,
            "fusszeile": fusszeile,
        },
    )
    parties = []
    for lg in ORDRE:
        if lg not in textes:
            continue
        t = textes[lg]
        lignes = [t.titre, "", *t.paragraphes]
        lignes += [f"{a}: {b}" for a, b in t.details]
        if t.cta and cta_url:
            lignes.append(f"{t.cta}: {cta_url}")
        parties.append(strip_tags("\n".join(lignes)))
    return "\n\n———\n\n".join(parties), html


def _betreff(sujet: str, textes: dict[str, Texte]) -> str:
    """Betreff ebenfalls zweisprachig : „Deutsch · Français“, sofern nicht schon geschehen."""
    fr = textes.get("fr")
    if fr is None or " · " in sujet or fr.titre in sujet:
        return sujet
    zweisprachig = f"{sujet} · {fr.titre}"
    return zweisprachig if len(zweisprachig) <= BETREFF_MAX else sujet


def absaetze(text: str) -> list[str]:
    return [a.strip() for a in text.split("\n\n") if a.strip()]


def mail_de_fr(
    email: str,
    de: tuple[str, list[str]],
    fr: tuple[str, list[str]],
    *,
    lien: str = "",
    cta: tuple[str, str] = ("In der App öffnen", "Ouvrir dans l'application"),
    details: tuple[list, list] = ((), ()),
    fail_silently: bool = True,
) -> bool:
    """Kurzform : `de`/`fr` = (Titel, [Absätze]), `details` = ([(Name, Wert)] DE, [...] FR)."""
    if not email:
        return False
    return bool(
        envoyer_email_cid(
            sujet=f"{de[0]} · {fr[0]}",
            destinataire=email,
            textes={
                "de": Texte(de[0], list(de[1]), list(details[0]), cta[0] if lien else ""),
                "fr": Texte(fr[0], list(fr[1]), list(details[1]), cta[1] if lien else ""),
            },
            lien=lien,
            fail_silently=fail_silently,
        )
    )


def envoyer_email_cid(
    *,
    sujet: str,
    destinataire: str,
    textes: dict[str, Texte],
    lien: str = "",
    fail_silently: bool = False,
    anhaenge: list[tuple[str, bytes, str]] | None = None,
    fusszeile: str = "",
) -> int:
    if destinataire.endswith(".invalid"):  # anonymisierte Person (apps.datenschutz)
        return 0
    sujet = _betreff(sujet, textes)
    corps_texte, corps_html = construire_email_cid(
        sujet=sujet, textes=textes, lien=lien, fusszeile=fusszeile
    )
    message = EmailMultiAlternatives(
        subject=sujet,
        body=corps_texte,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[destinataire],
    )
    message.attach_alternative(corps_html, "text/html")
    for dateiname, inhalt, mimetyp in anhaenge or []:
        message.attach(dateiname, inhalt, mimetyp)
    try:
        gesendet = message.send(fail_silently=False)
    except Exception as exc:
        _mail_fehler_protokollieren(exc)
        if fail_silently:
            return 0
        raise
    if gesendet:
        zaehlen(gesendet)
    return gesendet


def _mail_fehler_protokollieren(exc: Exception) -> None:
    """Fehlgeschlagenen Versand im Aktivitäts-Protokoll vermerken (nur Fehlerart, keine Adresse)."""
    try:
        from apps.accounts.services import log_audit_event

        log_audit_event("mail_fehler", fehler=type(exc).__name__)
    except Exception:  # pragma: no cover — das Protokoll darf den Versandpfad nie stören
        pass

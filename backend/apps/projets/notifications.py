"""Notifications in-app du volet "espace de travail" des projets (ajouté le 2026-10-06) — mêmes
conventions que apps.boutique.notifications : `notifier` ne fait rien pour un destinataire sans
compte User, jamais d'erreur bloquante. Pas d'email : les rappels restent dans la cloche."""

from apps.notifications.models import TypeNotification
from apps.notifications.services import notifier


def _lien(aufgabe) -> str:
    return f"/projets/{aufgabe.projet_id}/arbeitsbereich"


def notifier_aufgabe_zugewiesen(aufgabe, durch=None) -> None:
    """À la personne responsable d'une tâche, sauf si elle se l'assigne elle-même."""
    ziel = aufgabe.verantwortlich
    if ziel is None or (durch is not None and ziel.id == durch.id):
        return
    notifier(
        getattr(ziel, "user", None),
        TypeNotification.PROJEKT_AUFGABE_ZUGEWIESEN,
        titre=f"Nouvelle tâche : {aufgabe.titel}",
        message=f"Projet « {aufgabe.projet.titre} »",
        lien=_lien(aufgabe),
    )


def notifier_kommentar(kommentar) -> None:
    """Au/à la responsable et à l'auteur·e de la tâche, jamais à l'auteur·e du commentaire."""
    aufgabe = kommentar.aufgabe
    empfaenger = {}
    for membre in (aufgabe.verantwortlich, aufgabe.created_by):
        if membre is not None and (kommentar.autor is None or membre.id != kommentar.autor.id):
            empfaenger[membre.id] = membre
    for membre in empfaenger.values():
        notifier(
            getattr(membre, "user", None),
            TypeNotification.PROJEKT_AUFGABE_KOMMENTAR,
            titre=f"Nouveau commentaire : {aufgabe.titel}",
            message=kommentar.text[:140],
            lien=_lien(aufgabe),
        )


def notifier_aufgabe_faellig(aufgabe, heute: bool) -> None:
    ziel = aufgabe.verantwortlich
    vorspann = "À rendre aujourd'hui" if heute else "À rendre demain"
    notifier(
        getattr(ziel, "user", None),
        TypeNotification.PROJEKT_AUFGABE_FAELLIG,
        titre=f"{vorspann} : {aufgabe.titel}",
        message=f"Projet « {aufgabe.projet.titre} »",
        lien=_lien(aufgabe),
    )


def _stellen_lien(stelle) -> str:
    if stelle.projet_id is None:
        return "/projets?tab=hilfe"
    return f"/projets/{stelle.projet_id}/arbeitsbereich?reiter=stellen"


def _name(membre) -> str:
    return f"{membre.prenom} {membre.nom}".strip()


def notifier_bewerbung(bewerbung) -> None:
    """Projektstelle: an die Projektleitung. Freies Gesuch: an die Ersteller·in, die empfiehlt."""
    from .models import ProjetMitglied, RolleProjet

    stelle = bewerbung.stelle
    if stelle.projet_id is None:
        ziele = {}
        if stelle.created_by is not None and stelle.created_by_id != bewerbung.membre_id:
            ziele[stelle.created_by_id] = stelle.created_by
        titel = f"Nouvelle candidature d'aide : {stelle.titel}"
        zeile = f"{_name(bewerbung.membre)} — « {stelle.titel} »"
    else:
        ziele = {
            m.membre_id: m.membre
            for m in ProjetMitglied.objects.filter(
                projet=stelle.projet, rolle=RolleProjet.LEITUNG
            ).select_related("membre__user")
            if m.membre_id != bewerbung.membre_id
        }
        titel = f"Nouvelle candidature : {stelle.titel}"
        zeile = f"{_name(bewerbung.membre)} — « {stelle.projet.titre} »"
    for membre in ziele.values():
        notifier(
            getattr(membre, "user", None),
            TypeNotification.PROJEKT_BEWERBUNG,
            titre=titel,
            message=zeile,
            lien=_stellen_lien(stelle),
        )


def notifier_empfehlung(bewerbung, durch=None) -> None:
    """An alle, die genehmigen dürfen: eine Meldung wurde empfohlen und wartet auf die Freigabe."""
    from .hilfe import genehmiger_nutzer

    stelle = bewerbung.stelle
    for user in genehmiger_nutzer(ausser=getattr(durch, "pk", None)):
        notifier(
            user,
            TypeNotification.PROJEKT_BEWERBUNG,
            titre=f"À approuver : {stelle.titel}",
            message=f"{_name(bewerbung.membre)} est recommandé·e — approbation requise",
            lien=_stellen_lien(stelle),
        )


def notifier_bewerbung_entschieden(bewerbung) -> None:
    """An das Mitglied : Meldung angenommen oder abgelehnt (Glocke, Telegram/Push nach den
    persönlichen Einstellungen) ; bei freien Gesuchen zusätzlich per E-Mail mit dem Hinweis, die
    Kontaktperson im Chat zu erreichen. Kein automatisches Team."""
    from .hilfe import sende_mail
    from .models import StatutBewerbung

    stelle = bewerbung.stelle
    angenommen = bewerbung.status == StatutBewerbung.ANGENOMMEN
    frei = stelle.projet_id is None
    if frei:
        lien = "/projets?tab=hilfe"
        zeile = "Demande d'aide"
    else:
        lien = f"/projets/{stelle.projet_id}" + ("/arbeitsbereich" if angenommen else "")
        zeile = f"Projet « {stelle.projet.titre} »"
    notifier(
        getattr(bewerbung.membre, "user", None),
        TypeNotification.PROJEKT_BEWERBUNG_ENTSCHIEDEN,
        titre=("Candidature acceptée : " if angenommen else "Candidature refusée : ")
        + stelle.titel,
        message=zeile,
        lien=lien,
    )
    if frei:
        kontakt = stelle.created_by
        vorname = bewerbung.membre.prenom
        if angenommen:
            de = [f"Hallo {vorname},", "deine Meldung wurde genehmigt. Danke für deine Hilfe!"]
            fr = [
                f"Bonjour {vorname},",
                "votre candidature a été acceptée. Merci pour votre aide !",
            ]
            if kontakt is not None:
                de.append(
                    f"Ansprechperson: {_name(kontakt)}. Schreib ihr/ihm direkt im Chat der App, "
                    "um alles Weitere zu klären."
                )
                fr.append(
                    f"Personne de contact : {_name(kontakt)}. Écrivez-lui directement dans le "
                    "chat de l'application pour la suite."
                )
            titel = (f"Du bist dabei: {stelle.titel}", f"Vous êtes retenu·e : {stelle.titel}")
        else:
            de = [
                f"Hallo {vorname},",
                "leider können wir deine Meldung diesmal nicht berücksichtigen. Danke für dein "
                "Angebot!",
            ]
            fr = [
                f"Bonjour {vorname},",
                "nous ne pouvons malheureusement pas retenir votre candidature cette fois-ci. "
                "Merci pour votre proposition !",
            ]
            titel = (f"Hilfe gesucht: {stelle.titel}", f"Demande d'aide : {stelle.titel}")
        sende_mail(bewerbung.membre, (titel[0], de), (titel[1], fr))


def notifier_angebot_neu(angebot) -> None:
    """An alle, die genehmigen dürfen: ein Mitglied bietet von sich aus Hilfe an."""
    from .hilfe import genehmiger_nutzer

    for user in genehmiger_nutzer(
        ausser=getattr(getattr(angebot.membre, "user", None), "pk", None)
    ):
        notifier(
            user,
            TypeNotification.PROJEKT_BEWERBUNG,
            titre=f"Offre d'aide : {angebot.titel}",
            message=f"{_name(angebot.membre)} propose son aide — réponse attendue",
            lien="/projets?tab=hilfe&ansicht=angebote",
        )


def notifier_angebot_entschieden(angebot) -> None:
    """An das Mitglied: Angebot angenommen (mit Hinweis auf den Chat) oder abgelehnt. Glocke,
    Telegram/Push nach den persönlichen Einstellungen, zusätzlich eine kurze Mail."""
    from .hilfe import sende_mail
    from .models import StatutAngebot

    angenommen = angebot.status == StatutAngebot.ANGENOMMEN
    notifier(
        getattr(angebot.membre, "user", None),
        TypeNotification.PROJEKT_BEWERBUNG_ENTSCHIEDEN,
        titre=("Offre acceptée : " if angenommen else "Offre refusée : ") + angebot.titel,
        message=angebot.notiz[:140] or "Offre d'aide",
        lien="/projets?tab=hilfe&ansicht=meine",
    )
    vorname = angebot.membre.prenom
    if angenommen:
        titel = (f"Angebot angenommen: {angebot.titel}", f"Offre acceptée : {angebot.titel}")
        de = "dein Hilfeangebot wurde angenommen. Danke! Das Büro meldet sich bei dir."
        fr = "votre offre d'aide a été acceptée. Merci ! Le bureau vous contactera."
    else:
        titel = (f"Dein Hilfeangebot: {angebot.titel}", f"Votre offre d'aide : {angebot.titel}")
        de = "leider können wir dein Angebot im Moment nicht einsetzen. Danke dir!"
        fr = "nous ne pouvons pas utiliser votre offre pour le moment. Merci de vouloir aider !"
    notiz_de = [f"Nachricht des Büros: {angebot.notiz}"] if angebot.notiz else []
    notiz_fr = [f"Message du bureau : {angebot.notiz}"] if angebot.notiz else []
    sende_mail(
        angebot.membre,
        (titel[0], [f"Hallo {vorname},", de, *notiz_de]),
        (titel[1], [f"Bonjour {vorname},", fr, *notiz_fr]),
    )

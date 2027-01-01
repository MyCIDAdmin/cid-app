"""Nachrichten zum Organigramm : Bitte um Zustimmung und Erinnerung vor dem Ende einer Amtszeit."""

from django.db.models import Q

from apps.notifications.anlaesse import mail_an
from apps.notifications.email_cid import mail_de_fr
from apps.notifications.models import TypeNotification
from apps.notifications.services import notifier
from apps.rbac.models import NiveauAcces, RoleModulePermission

from .services import SEITE, SEITE_VEROEFFENTLICHEN


def verwalter(seite: str = SEITE) -> list:
    """Aktive Konten mit Schreibrecht auf `seite` ; App-Administratoren immer."""
    from apps.accounts.models import Role, User

    rollen = set(
        RoleModulePermission.objects.filter(
            module=seite, niveau_acces=NiveauAcces.LECTURE_ECRITURE, role__actif=True
        ).values_list("role__slug", flat=True)
    ) | {Role.SUPER_ADMIN}
    return list(
        User.objects.filter(is_active=True)
        .filter(Q(role__in=rollen) | Q(role_assignments__role__slug__in=rollen))
        .distinct()
    )


def frage_zustimmung_an(person) -> None:
    user = getattr(person.membre, "user", None)
    if user is None or not user.is_active:
        return
    notifier(
        user,
        TypeNotification.ORGANIGRAMM,
        titre="Du stehst im Organigramm · Vous êtes dans l'organigramme",
        message="Entscheide, wer Name und Bild sieht · Choisissez qui voit votre nom et photo",
        lien="/verein",
    )
    if not mail_an("organigramm", user):
        return
    mail_de_fr(
        user.email,
        (
            "Du stehst im Organigramm des Vereins",
            [
                f"Hallo {person.membre.prenom},",
                "du bist im Organigramm von Clubistes in Deutschland eingetragen. Bitte entscheide "
                "in der App, ob dein Name und dein Bild öffentlich, nur für angemeldete Personen "
                "oder gar nicht gezeigt werden.",
                "Solange du nichts auswählst, steht auf der öffentlichen Seite nur die Funktion. "
                "Deine Entscheidung kannst du jederzeit ändern.",
            ],
        ),
        (
            "Vous figurez dans l'organigramme de l'association",
            [
                f"Bonjour {person.membre.prenom},",
                "vous figurez dans l'organigramme de Clubistes in Deutschland. Merci de choisir "
                "dans l'application si votre nom et votre photo sont publics, réservés aux "
                "personnes connectées ou non affichés.",
                "Tant que vous n'avez rien choisi, la page publique n'affiche que la fonction. "
                "Vous pouvez modifier votre choix à tout moment.",
            ],
        ),
        lien="/verein",
        cta=("Jetzt entscheiden", "Choisir maintenant"),
    )


def bitte_um_freigabe(user) -> int:
    """Wer nur bearbeiten darf, bittet die Berechtigten um das Veröffentlichen (nur Glocke)."""
    from apps.aktivitaet.services import name_von

    empfaenger = [u for u in verwalter(SEITE_VEROEFFENTLICHEN) if u.pk != user.pk]
    for u in empfaenger:
        notifier(
            u,
            TypeNotification.ORGANIGRAMM,
            titre="Organigramm prüfen und veröffentlichen · Organigramme à publier",
            message=f"{name_von(user)} hat Änderungen vorbereitet · a préparé des modifications",
            lien="/admin/organigramm",
        )
    return len(empfaenger)


def erinnere_amtszeiten(knoten: list) -> None:
    de = [(k.titel_de, f"{k.person.anzeigename}, bis {k.amtszeit_bis:%d.%m.%Y}") for k in knoten]
    fr = [
        (k.titel_fr or k.titel_de, f"{k.person.anzeigename}, jusqu'au {k.amtszeit_bis:%d.%m.%Y}")
        for k in knoten
    ]
    for user in verwalter():
        notifier(
            user,
            TypeNotification.ORGANIGRAMM,
            titre="Amtszeit endet bald · Fin de mandat proche",
            message=", ".join(k.titel_de for k in knoten)[:200],
            lien="/admin/organigramm",
        )
        if not mail_an("organigramm", user):
            continue
        mail_de_fr(
            user.email,
            (
                "Amtszeiten enden bald",
                ["bei diesen Ämtern endet die Amtszeit bald oder ist schon abgelaufen:"],
            ),
            (
                "Des mandats arrivent à échéance",
                ["le mandat de ces fonctions se termine bientôt ou est déjà terminé :"],
            ),
            details=(de, fr),
            lien="/admin/organigramm",
        )

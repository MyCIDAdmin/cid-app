/**
 * Sidebar principale (desktop, ≥1024px — `hidden lg:flex`, voir `MobileNavDrawer.tsx` pour
 * l'équivalent mobile) — fond sombre --sb (#1A0000), cf mockup .sidebar. La liste de navigation
 * s'enrichit au fil des phases d'implémentation.
 *
 * Refonte du 2026-09-22 (retour utilisateur : "Die Sidebar mit der Scrollbar stört mich. Ich
 * möchte eine modernere Darstellung als Menü-Button und/oder Tabs") : le nombre de modules a fini
 * par dépasser la hauteur de l'écran même en mode rail (27 items pour un super_admin, ~40px
 * chacun ≈ 1150px, largement au-delà d'un viewport desktop courant), d'où la scrollbar native
 * disgracieuse remontée par l'utilisateur. Le mode rail (repliée) n'affiche donc plus les items
 * à plat mais un icône PAR GROUPE (GROUP_ICONS) : cliquer sur un groupe ouvre un flyout listant
 * ses items, comme la barre d'activité de VS Code ou la sidebar de Slack — 4 groupes tiennent
 * toujours en hauteur sans défilement, quel que soit le rôle. Le mode déplié (accordéon par
 * groupe, historique) reste inchangé et accessible via le même bouton de bascule qu'avant.
 *
 * Repliable ("Die Sidebar muss einklappbar sein") : la préférence de repli est persistée (voir
 * uiStore, désormais repliée par défaut) et survit donc à un rechargement de page.
 *
 * Groupes ("Kann man die Module clustern ?", pour se passer du défilement) : le mockup de
 * référence organise déjà sa nav en groupes nommés (sbg/sbl : Général, Communauté, Contenu,
 * Administration...) plutôt qu'en une seule liste plate — NAV_ITEMS reprend ce découpage (adapté
 * aux modules réellement construits) via son champ `group`. Dépliée, la sidebar affiche des
 * en-têtes de groupe cliquables (accordéon) ; repliée, chaque groupe devient un bouton-icône
 * ouvrant son flyout (voir plus haut).
 *
 * Un seul item actif à la fois, même quand deux `to` sont préfixes l'un de l'autre (bug corrigé
 * le 2026-09-21, retour utilisateur : "Wenn ich auf Shop dann auf Meine Bestellungen klicke,
 * bleiben beide highlighted"). `useSidebarNav` (exporté pour `MobileNavDrawer.tsx`, qui a besoin
 * exactement de la même logique plutôt que de la dupliquer) calcule donc, pour tout le menu, LE
 * seul item dont le `to` correspond ET qui est le plus spécifique (le plus long) — remplace le
 * calcul d'activité intégré de <NavLink> par un simple <Link> + comparaison directe.
 *
 * "Mes commandes"/"Mes bons d'achat" repliées dans Boutique (demande utilisateur du 2026-09-23 :
 * "'Meine Bestellungen' und 'Meine Gutscheine' in die Boutique verschieben") : ces deux entrées,
 * ajoutées respectivement le 2026-09-19 et le 2026-09-23 avec leurs propres routes/items, ont été
 * retirées de NAV_ITEMS — elles vivent désormais comme onglets de BoutiquePage (`/boutique?
 * onglet=commandes`/`?onglet=bons_achat`, voir App.tsx), le bug de double-highlight décrit
 * ci-dessus n'a donc plus lieu d'être pour "/boutique" (plus de sous-route partageant son
 * préfixe avec un item dédié).
 *
 * Le clic sur l'en-tête est la seule source de vérité pour replier/déplier un groupe en mode
 * déplié (bug corrigé : une première version forçait aussi le dépli du groupe contenant la page
 * active, ce qui rendait "Général" impossible à replier en pratique — il contient le tableau de
 * bord, donc quasiment toujours actif). Un groupe replié qui contient quand même la page active
 * se contente d'un en-tête mis en évidence (texte plus clair), sans forcer l'ouverture — la
 * préférence de l'utilisateur passe toujours avant.
 */
import {
  IconBuildingBank,
  IconActivityHeartbeat,
  IconLockAccess,
  IconShieldLock,
  IconAdjustments,
  IconBellRinging,
  IconBroadcast,
  IconBuildingStore,
  IconHeartHandshake,
  IconCalendarEvent,
  IconCalendarMonth,
  IconCalendarPlus,
  IconCar,
  IconChartArea,
  IconReceipt2,
  IconChevronDown,
  IconChevronLeft,
  IconChevronRight,
  IconClipboardCheck,
  IconClockDollar,
  IconFileCheck,
  IconFolderCog,
  IconGavel,
  IconHelpCircle,
  IconIdBadge,
  IconIdBadge2,
  IconHome,
  IconLayoutDashboard,
  IconMessages,
  IconMailCog,
  IconMapPin,
  IconFileText,
  IconSitemap,
  IconMessageCircle2,
  IconNews,
  IconPhoto,
  IconPhotoEdit,
  IconSettings,
  IconShirtSport,
  IconShoppingBag,
  IconTag,
  IconTargetArrow,
  IconUserCog,
  IconUsers,
  IconUsersGroup,
  IconVideo,
} from "@tabler/icons-react";
import { type ComponentType, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { useTranslation } from "react-i18next";
import { Link, useLocation } from "react-router-dom";

import { SEITE_AUFSICHT } from "../../hooks/useAufsicht";
import { useOffeneAuffaelligkeiten } from "../../hooks/useAktivitaet";
import { useMarquerLuesPrefixe, useNotificationsNonLues } from "../../hooks/useNotifications";
import { useMesAcces, useVisibiliteEffective } from "../../hooks/useRbac";
import { ROLE_LEVELS, hasRoleAtLeast, useAuthStore } from "../../store/authStore";
import { type SidebarGroupKey, type SidebarSubgroupKey, useUiStore } from "../../store/uiStore";
import { pageEstAccessible } from "../../types/rbac";
import BrandLogo from "../ui/BrandLogo";

export type NavIcon = ComponentType<{ size?: number | string; className?: string }>;

export interface NavItem {
  to: string;
  /** Weitere Pfad-Präfixe, die zu diesem Menüpunkt gehören (z. B. „/wahlen“ unter „Abstimmungen
   * & Wahlen“ — ein Menüpunkt, zwei Reiter, Welle 2e). Wirkt auf Hervorhebung, Gruppe, Modul
   * und Benachrichtigungspunkt, nicht auf das Link-Ziel. */
  extraPrefixes?: string[];
  labelKey: string;
  icon: NavIcon;
  group: SidebarGroupKey;
  /** Mutuellement exclusif avec `pageSlug` (même principe que RequireRole, voir
   * components/RequireRole.tsx) — un item réservé à un rôle système fixe, jamais piloté par la
   * matrice (ex. "/admin/roles", volontairement hors matrice). */
  minRoleLevel?: number;
  /** Zusammen mit `minRoleLevel` : dieses Recht der Matrix genügt ebenfalls. */
  oderSeite?: string;
  /** Phase D (ajoutée le 2026-09-23) : visibilité pilotée par la matrice apps.rbac
   * (`has_admin_page_access`, voir hooks/useRbac.ts::useMesAcces) plutôt que par un seuil
   * `minRoleLevel` statique — l'item disparaît/apparaît selon ce qu'un Administrateur App a
   * configuré pour le rôle courant, y compris pour un rôle système (real enforcement). */
  pageSlug?: string;
  /** Mit `pageSlug` : nur mit „Lesen & Schreiben“ zeigen. */
  nurSchreiben?: boolean;
  /** Bug corrigé le 2026-09-28 (retour utilisateur : masquer un module dans l'admin Django
   * "ModuleVisibiliteMembre" restait sans effet sur la Sidebar) — slug d'un des 10 modules de
   * `apps.rbac.registry.MODULES`, voir hooks/useRbac.ts::useVisibiliteEffective. Mécanisme
   * DISTINCT de `pageSlug` ci-dessus (mutuellement applicable, un item peut n'avoir ni l'un ni
   * l'autre) : `ModuleVisibiliteMembre` ne concerne QUE le rôle système "Membre Normal" (voir sa
   * docstring backend) — un rôle supérieur voit toujours l'item, quel que soit ce réglage. */
  module?: string;
}

// Ordre d'affichage des groupes + libellé i18n de leur en-tête (nav_groupe.* dans common.json).
// Constantes volontairement co-localisées avec le composant Sidebar (consommées aussi par
// MobileNavDrawer) plutôt que déplacées dans un fichier séparé — react-refresh/only-export-
// components ne dégrade que le Fast Refresh en dev, pas le comportement runtime.
// eslint-disable-next-line react-refresh/only-export-components
export const GROUP_ORDER: SidebarGroupKey[] = [
  "general",
  "communaute",
  "contenu",
  "administration",
];
// eslint-disable-next-line react-refresh/only-export-components
export const GROUP_LABEL_KEYS: Record<SidebarGroupKey, string> = {
  general: "nav_groupe.general",
  communaute: "nav_groupe.communaute",
  contenu: "nav_groupe.contenu",
  administration: "nav_groupe.administration",
};

// Untergruppen der Gruppe "administration" (Redesign vom 2026-10-07, Variante A: nach
// Fachbereich) in fester Reihenfolge, mit Label-Key (nav_untergruppe.* in common.json).
// eslint-disable-next-line react-refresh/only-export-components
export const SUBGROUP_ORDER: SidebarSubgroupKey[] = [
  "mitglieder",
  "finanzen",
  "aktivitaeten",
  "community",
  "system",
];
// eslint-disable-next-line react-refresh/only-export-components
export const SUBGROUP_LABEL_KEYS: Record<SidebarSubgroupKey, string> = {
  mitglieder: "nav_untergruppe.mitglieder",
  finanzen: "nav_untergruppe.finanzen",
  aktivitaeten: "nav_untergruppe.aktivitaeten",
  community: "nav_untergruppe.community",
  system: "nav_untergruppe.system",
};

// Zuordnung + Reihenfolge der Verwaltungs-Einträge innerhalb ihrer Untergruppe.
const ADMIN_SUBGROUPS: Record<SidebarSubgroupKey, string[]> = {
  mitglieder: ["/membres", "/inscriptions", "/admin/campagnes-adhesion", "/admin/justificatifs"],
  finanzen: [
    "/admin/finances",
    "/cotisations/en-attente",
    "/cotisations/relances",
    "/admin/zahlungskorrekturen",
    "/admin/zahlungsverbindungen",
    "/admin/articles-cotisation",
    "/stats",
  ],
  aktivitaeten: ["/admin/events", "/admin/projets", "/admin/boutique", "/admin/partner"],
  community: [
    "/admin/support",
    "/admin/quiz",
    "/admin/albums",
    "/admin/organigramm",
    "/admin/ueber-uns",
    "/admin/regionen",
    "/admin/fan-club-logos",
    "/admin/configuration-site",
  ],
  system: [
    "/admin/roles",
    "/admin/einstellungen",
    "/admin/notifications",
    "/admin/aktivitaet",
    "/admin/tresor",
    "/admin/datenschutz",
  ],
};

// Icône représentative par groupe (mode rail replié uniquement, voir docstring de module) — un
// seul bouton-icône par groupe plutôt qu'un par item, donc un choix distinct des icônes déjà
// prises par les items eux-mêmes n'est pas nécessaire (jamais affichés côte à côte).
const GROUP_ICONS: Record<SidebarGroupKey, NavIcon> = {
  general: IconLayoutDashboard,
  communaute: IconUsersGroup,
  contenu: IconPhoto,
  administration: IconSettings,
};

// eslint-disable-next-line react-refresh/only-export-components -- voir commentaire GROUP_ORDER
export const NAV_ITEMS: NavItem[] = [
  // Startseite (point 1.2, 2026-10-05) : un utilisateur connecté reste sur "/" (AccueilTab dans
  // l'AppLayout, voir HomeRoute.tsx) — entrée de menu pour y revenir.
  { to: "/", labelKey: "nav.startseite", icon: IconHome, group: "general" },
  { to: "/dashboard", labelKey: "nav.dashboard", icon: IconLayoutDashboard, group: "general" },
  // Mitglieder (Oktober 2026) : zog aus „Allgemein“ in die Verwaltung, Untergruppe „Mitglieder &
  // Zugang“ (siehe ADMIN_SUBGROUPS). Der Menüpunkt erscheint nur noch ab RH ; Mitglieder ohne
  // Verwaltungsrolle erreichen ihre eigene Karte über Profil und „Meine Mitgliedschaft“ (die Route
  // selbst bleibt offen, das Backend begrenzt sie weiter auf die eigene Karte). Wie alle Einträge
  // der Verwaltung ohne `module` (kein Modul-Hintergrundbild, kein Sichtbarkeits-Schalter).
  {
    to: "/membres",
    labelKey: "nav.membres",
    icon: IconUsers,
    group: "administration",
    pageSlug: "page_membres", // Startwert: RH und höher (Rechte-Umbau Nov. 2026)
  },
  // Phase F (2026-09-26, fusion "Mitgliedsbeitrag" -> "Meine Mitgliedschaft", exigence
  // utilisateur non negociable) : l'entree "Mitgliedsbeitrag" (/cotisation) a ete retiree — tout
  // son contenu vit desormais sous /mon-adhesion (voir PaiementStepper.tsx, rendu par
  // MonAdhesionPage.tsx). La route /cotisation reste techniquement presente (voir
  // pages/cotisations/CotisationRedirect.tsx) pour les deep-links existants, mais n'a plus
  // d'entree de navigation. `module: "adhesions"` (pas "cotisations", fusionné dedans) : c'est le
  // module de registry.MODULES le plus proche de ce que cette page représente désormais.
  {
    to: "/mon-adhesion",
    labelKey: "nav.mon_adhesion",
    icon: IconIdBadge,
    group: "general",
    module: "adhesions",
  },
  // Événements + Covoiturage (mockup #pg-evenements/#pg-covoiturage, FDD §3.4) — ouverts à tout
  // authentifié, même principe que /mon-adhesion : le backend scope déjà le queryset (événements
  // publiés uniquement en dessous de Bureau Admin, voir EvenementViewSet.get_queryset). Même
  // module "evenements" pour les deux entrées (le covoiturage vit dans apps.evenements, voir
  // CLAUDE.md §3) — masquer le module masque logiquement les deux à la fois.
  {
    to: "/evenements",
    labelKey: "nav.evenements",
    icon: IconCalendarEvent,
    group: "general",
    module: "evenements",
  },
  {
    to: "/reisen",
    labelKey: "nav.covoiturage",
    icon: IconCar,
    group: "general",
    module: "covoiturage",
  },
  // Kalender (Release 15) : Vereins- und Büro-Kalender ; Ansichten/Rechte prüft das Backend.
  {
    to: "/kalender",
    labelKey: "nav.kalender",
    icon: IconCalendarMonth,
    group: "general",
    module: "kalender",
  },
  // Unser Verein (30.12.2026) : Organigramm und „Über uns“, für jedes Konto.
  {
    to: "/verein",
    labelKey: "nav.verein",
    icon: IconSitemap,
    group: "general",
    module: "verein",
  },
  // Regionen (Release 26) : offen für jedes Konto (auch Fans), Details prüft das Backend.
  {
    to: "/regionen",
    labelKey: "nav.regionen",
    icon: IconMapPin,
    group: "general",
    module: "regionen",
  },
  // Projets & Actions (module ajouté le 2026-09-22 sur demande utilisateur) — ouvert à tout
  // authentifié, même principe que /evenements : le backend ne renvoie de toute façon pas les
  // projets "en_preparation" à un rôle < Bureau Admin (voir ProjetViewSet.get_queryset).
  {
    to: "/projets",
    labelKey: "nav.projets",
    icon: IconTargetArrow,
    group: "general",
    module: "projets",
  },
  // Catalogue boutique (mockup #pg-boutique) — ouvert à tout authentifié, même principe que
  // /mon-adhesion : le backend scope déjà le queryset (produits publiés uniquement en dessous
  // de Bureau Admin, voir ProduitViewSet.get_queryset).
  // "Mes commandes" et "Mes bons d'achat" n'ont plus leur propre entrée depuis le 2026-09-23
  // (voir docstring de module) — accessibles comme onglets de cette même page.
  {
    to: "/boutique",
    labelKey: "nav.boutique",
    icon: IconShoppingBag,
    group: "general",
    module: "boutique",
  },
  // Fil d'actualité + Forum (mockup #pg-fil/#pg-forum, Release Plan §3.2, Phase 4A) — ouverts à
  // tout authentifié, même principe que /mon-adhesion : le backend scope déjà la visibilité (voir
  // PublicationViewSet/SujetViewSet.get_queryset). Depuis le 2026-10-11, chaque entrée a sa PROPRE
  // clé `module` (fil/forum/messagerie/groupes/live/quiz/albums/covoiturage — voir
  // apps.rbac.registry.MENU_ITEMS) : elles se règlent individuellement dans le tableau
  // Sichtbarkeit, alors qu'elles partageaient jusque-là la seule clé "communaute".
  { to: "/fil", labelKey: "nav.fil", icon: IconNews, group: "communaute", module: "fil" },
  {
    to: "/forum",
    labelKey: "nav.forum",
    icon: IconMessageCircle2,
    group: "communaute",
    module: "forum",
  },
  // Chats (Oktober 2026) : Nachrichten und Chatgruppen sind zu einem Modul zusammengeführt
  // (Konzept_Chats_Zusammenfuehrung) — ein Menüpunkt, Schlüssel „messagerie“ ; die alten Adressen
  // /messagerie und /groupes leiten weiter (siehe App.tsx).
  {
    to: "/chats",
    labelKey: "nav.chats",
    icon: IconMessages,
    group: "communaute",
    module: "messagerie",
  },
  // Live Match (mockup #pg-live, Release Plan §3.2, troisième lot Phase 4B) — ouvert à tout
  // authentifié, même principe que /fil et /groupes.
  {
    to: "/live",
    labelKey: "nav.live",
    icon: IconBroadcast,
    group: "communaute",
    module: "live",
  },
  // Albums photos, Quiz (mockup #pg-albums/#pg-quiz) + Votes & Élections (mockup #pg-vote, FDD
  // §3.5/F-008) — ouverts à tout authentifié : le backend scope déjà la visibilité (résultats de
  // vote masqués tant que non clôturé, voir VoteSessionViewSet.resultats ; la création/clôture de
  // session reste gérée par la page elle-même pour l'exception Dir. Financier, voir VotePage).
  {
    to: "/albums",
    labelKey: "nav.albums",
    icon: IconPhoto,
    group: "contenu",
    // Clé de visibilité propre (point 9, 2026-10-05) : les Fotoalben doivent pouvoir être
    // montrés à un non-membre sans ouvrir le reste de la communauté — voir
    // apps.rbac.registry.VISIBILITE_KEYS.
    module: "albums",
  },
  {
    to: "/quiz",
    labelKey: "nav.quiz",
    icon: IconHelpCircle,
    group: "contenu",
    module: "quiz",
  },
  // Ein Menüpunkt, zwei Reiter (Welle 2e): „/wahlen“ ist der zweite Reiter von „/votes“.
  {
    to: "/votes",
    extraPrefixes: ["/wahlen"],
    labelKey: "nav.votes",
    icon: IconGavel,
    group: "contenu",
    module: "vote",
  },
  // Gestion des quiz (mockup #pg-quiz) — Bureau Admin+ seulement, même niveau que
  // GestionQuizPermission côté API.
  // Phase D (ajoutée le 2026-09-23) : ces 13 items sont désormais pilotés par la matrice
  // apps.rbac (`pageSlug`) plutôt qu'un `minRoleLevel` statique — le seuil de départ (valeur
  // seedée par la migration 0003) reste identique à l'ancien `minRoleLevel` indiqué en
  // commentaire, mais un Administrateur App peut désormais l'ouvrir/fermer par rôle système sans
  // déploiement (voir useSidebarNav ci-dessous et RequireRole/App.tsx pour le gate de route
  // correspondant). "/admin/roles" reste seul sur `minRoleLevel` (hors matrice, volontairement).
  {
    to: "/admin/quiz",
    labelKey: "nav.admin_quiz",
    icon: IconSettings,
    group: "administration",
    pageSlug: "page_quiz", // seuil de départ : Bureau Admin
  },
  {
    to: "/admin/boutique",
    labelKey: "nav.admin_boutique",
    icon: IconBuildingStore,
    group: "administration",
    pageSlug: "page_boutique", // seuil de départ : Bureau Admin
  },
  {
    to: "/admin/events",
    labelKey: "nav.admin_events",
    icon: IconCalendarPlus,
    group: "administration",
    pageSlug: "page_events", // seuil de départ : Bureau Admin
  },
  {
    to: "/stats",
    labelKey: "nav.stats",
    icon: IconChartArea,
    group: "administration",
    pageSlug: "page_stats", // seuil de départ : Bureau Admin
  },
  {
    to: "/admin/finances",
    labelKey: "nav.finances",
    icon: IconReceipt2,
    group: "administration",
    pageSlug: "page_finances", // seuil de départ : Directeur Financier (écriture), Bureau Admin (lecture)
  },
  // La route elle-même est aussi gated côté App.tsx (RequireRole, pageSlug="page_inscriptions").
  {
    to: "/inscriptions",
    labelKey: "nav.inscriptions",
    icon: IconClipboardCheck,
    group: "administration",
    pageSlug: "page_inscriptions", // seuil de départ : RH
  },
  {
    to: "/admin/justificatifs",
    labelKey: "nav.admin_justificatifs",
    icon: IconFileCheck,
    group: "administration",
    pageSlug: "page_justificatifs", // seuil de départ : RH
  },
  {
    to: "/admin/campagnes-adhesion",
    labelKey: "nav.admin_adhesions",
    icon: IconIdBadge2,
    group: "administration",
    pageSlug: "page_campagnes_adhesion", // seuil de départ : Bureau Admin
  },
  {
    to: "/cotisations/en-attente",
    labelKey: "nav.cotisations_en_attente",
    icon: IconClockDollar,
    group: "administration",
    pageSlug: "page_cotisations_attente", // seuil de départ : Directeur Financier
  },
  {
    to: "/cotisations/relances",
    labelKey: "nav.configuration_relance",
    icon: IconBellRinging,
    group: "administration",
    pageSlug: "page_cotisations_relances", // seuil de départ : Directeur Financier
  },
  {
    to: "/admin/zahlungskorrekturen",
    labelKey: "nav.zahlungskorrekturen",
    icon: IconClockDollar,
    group: "administration",
    pageSlug: "page_zahlungskorrekturen", // Startwert : Bureau Admin
  },
  // Bank- und PayPal-Daten : ohne Matrix (Zahlungen ließen sich sonst umleiten), Lesen ab
  // Finanzdirektor, Ändern nur App-Administrator.
  {
    to: "/admin/zahlungsverbindungen",
    labelKey: "nav.zahlungsverbindungen",
    icon: IconBuildingBank,
    group: "administration",
    minRoleLevel: ROLE_LEVELS.dir_financier,
  },
  // Gestion des rôles utilisateurs (SCD §4.2/§8.1) — Admin App seulement, même niveau que
  // UsersListView/ChangeUserRoleView côté API. Volontairement HORS matrice (risque
  // d'auto-escalade, décision confirmée avec l'utilisateur) — reste sur minRoleLevel.
  {
    to: "/admin/roles",
    labelKey: "nav.gestion_roles",
    icon: IconUserCog,
    group: "administration",
    minRoleLevel: ROLE_LEVELS.super_admin,
  },
  // Aktivität (Release 36) — eigene Seite statt Reiter der Rollenverwaltung ; App-Administrator,
  // wie /admin/roles hors matrice. Zähler = offene Auffälligkeiten (siehe NavItemLink).
  {
    to: "/admin/aktivitaet",
    labelKey: "nav.aktivitaet",
    icon: IconActivityHeartbeat,
    group: "administration",
    minRoleLevel: ROLE_LEVELS.super_admin,
    oderSeite: SEITE_AUFSICHT,
  },
  // Tresor (2027-01-01) — Vereinszugänge, im Browser verschlüsselt.
  {
    to: "/admin/tresor",
    labelKey: "nav.tresor",
    icon: IconLockAccess,
    group: "administration",
    minRoleLevel: ROLE_LEVELS.super_admin,
  },
  // Datenschutz (2026-12-29) — Löschanträge und Anonymisierung ; Finanzdirektor : nur Archiv.
  {
    to: "/admin/datenschutz",
    labelKey: "nav.datenschutz",
    icon: IconShieldLock,
    group: "administration",
    minRoleLevel: ROLE_LEVELS.dir_financier,
    oderSeite: SEITE_AUFSICHT,
  },
  // Zentrale Einstellungen (2026-10-20) — App-Administrator, wie /admin/roles hors matrice.
  {
    to: "/admin/einstellungen",
    labelKey: "nav.zentrale_einstellungen",
    icon: IconAdjustments,
    group: "administration",
    minRoleLevel: ROLE_LEVELS.super_admin,
  },
  {
    to: "/admin/articles-cotisation",
    labelKey: "nav.articles_cotisation",
    icon: IconTag,
    group: "administration",
    pageSlug: "page_articles_cotisation", // seuil de départ : Administrateur App
  },
  {
    to: "/admin/notifications",
    labelKey: "nav.parametres_notification",
    icon: IconMailCog,
    group: "administration",
    pageSlug: "page_notifications_params", // seuil de départ : Administrateur App
  },
  {
    to: "/admin/projets",
    labelKey: "nav.admin_projets",
    icon: IconFolderCog,
    group: "administration",
    pageSlug: "page_projets", // seuil de départ : Bureau Admin
  },
  {
    to: "/admin/albums",
    labelKey: "nav.admin_albums",
    icon: IconPhotoEdit,
    group: "administration",
    pageSlug: "page_albums", // seuil de départ : Bureau Admin
  },
  // Vidéo de fond du hero de la page d'accueil publique (Phase 5, "Startseite Hero-Video",
  // demande utilisateur du 2026-09-27) — `minRoleLevel` direct plutôt qu'un `pageSlug` de la
  // matrice apps.rbac (PAGES_ADMIN est une liste EXPLICITE des pages nommées par l'utilisateur,
  // voir docstring apps.rbac.registry côté backend) : même choix que /admin/roles ci-dessus pour
  // ce réglage ponctuel, hors matrice.
  {
    to: "/admin/configuration-site",
    labelKey: "nav.configuration_site",
    icon: IconVideo,
    group: "administration",
    pageSlug: "page_configuration_site", // Matrix der Rollenverwaltung (seit 2026-10-12)
  },
  // Business Partner & Lieferanten (Nutzerwunsch 2026-10-07) — Lesen ab RH, Pflegen ab Bureau
  // Admin (PartnerPermission) ; minRoleLevel direkt, hors matrice apps.rbac.
  {
    to: "/admin/partner",
    labelKey: "nav.admin_partner",
    icon: IconHeartHandshake,
    group: "administration",
    pageSlug: "page_partner", // Matrix der Rollenverwaltung (seit 2026-10-12)
  },
  // Logos d'équipes du Fan-Club (retour utilisateur du 2026-09-28 : "Fan-Club: Vereins-Logos
  // anzeigen + Upload-Möglichkeit") — même raisonnement que /admin/configuration-site
  // ci-dessus (minRoleLevel direct, hors matrice apps.rbac : réglage ponctuel, pas une page
  // nommée dans PAGES_ADMIN).
  {
    to: "/admin/fan-club-logos",
    labelKey: "nav.fan_club_logos",
    icon: IconShirtSport,
    group: "administration",
    pageSlug: "page_fan_club_logos", // Matrix der Rollenverwaltung (seit 2026-10-12)
  },
  // Regionen-Struktur (Release 26) : nur App Admin (Backend IsSuperAdmin).
  // Tickets bearbeiten (2027-01-01) ; eigene Tickets liegen weiter unter /support.
  {
    to: "/admin/support",
    labelKey: "nav.support_tickets",
    icon: IconHelpCircle,
    group: "administration",
    pageSlug: "page_support",
    nurSchreiben: true,
  },
  {
    to: "/admin/organigramm",
    labelKey: "nav.organigramm",
    icon: IconSitemap,
    group: "administration",
    pageSlug: "page_organigramm", // Startwert : RH bearbeitet, Finanzdirektor liest
  },
  {
    to: "/admin/ueber-uns",
    labelKey: "nav.ueber_uns",
    icon: IconFileText,
    group: "administration",
    pageSlug: "page_ueber_uns", // Startwert : Bureau Admin
  },
  {
    to: "/admin/regionen",
    labelKey: "nav.admin_regionen",
    icon: IconMapPin,
    group: "administration",
    minRoleLevel: ROLE_LEVELS.super_admin,
  },
];

export interface SidebarNavSubgroup {
  key: SidebarSubgroupKey;
  items: NavItem[];
  hasActiveItem: boolean;
  /** Neuigkeit (roter/gelber Punkt) bei mindestens einem Eintrag dieser Untergruppe. */
  hasSignal: boolean;
}

export interface SidebarNavGroup {
  key: SidebarGroupKey;
  /** Flach, bei Gruppen mit Untergruppen bereits in Untergruppen-Reihenfolge sortiert. */
  items: NavItem[];
  hasActiveItem: boolean;
  /** Neuigkeit bei mindestens einem Eintrag der Gruppe. */
  hasSignal: boolean;
  /** Nur für "administration" gefüllt, sonst leer. */
  subgroups: SidebarNavSubgroup[];
}

/** Alle Pfad-Präfixe eines Menüpunkts (Hauptpfad plus `extraPrefixes`). */
function praefixeVon(item: NavItem): string[] {
  return [item.to, ...(item.extraPrefixes ?? [])];
}

/** Länge des längsten Präfixes von `item`, das auf `pathname` passt, sonst -1. */
function treffer(item: NavItem, pathname: string): number {
  return praefixeVon(item).reduce(
    (best, p) =>
      (pathname === p || pathname.startsWith(`${p}/`)) && p.length > best ? p.length : best,
    -1,
  );
}

/** Der Menüpunkt mit dem längsten (spezifischsten) passenden Präfix für `pathname`. */
function besterItem(items: NavItem[], pathname: string): NavItem | null {
  let bester: NavItem | null = null;
  let laenge = -1;
  for (const item of items) {
    const l = treffer(item, pathname);
    if (l > laenge) {
      bester = item;
      laenge = l;
    }
  }
  return bester;
}

/**
 * Groupe (`SidebarGroupKey`) de la page correspondant à `pathname`, ou `null` si aucun item de
 * NAV_ITEMS ne correspond (ex. `/login`, `/register`, la nouvelle page d'accueil publique elle-
 * même) — ajouté le 2026-09-26 (plan "Öffentliche mycid.org-Startseite" section B) pour qu'
 * AppLayout.tsx sache si le PublicFooter doit apparaître sous la page courante (uniquement pour
 * les groupes "general"/"communaute"/"contenu", jamais "administration", décision utilisateur).
 * Même comparaison de préfixe le-plus-long que `useSidebarNav.activeTo` ci-dessous, mais SANS
 * filtrer par rôle/accès matrice : le footer est une question de mise en page, pas de permission
 * (une page déjà rendue est par définition accessible à l'utilisateur courant).
 */
// eslint-disable-next-line react-refresh/only-export-components -- voir commentaire GROUP_ORDER
export function getGroupForPath(pathname: string): SidebarGroupKey | null {
  return besterItem(NAV_ITEMS, pathname)?.group ?? null;
}

/**
 * Slug de module (`NavItem.module`) de la page correspondant à `pathname`, ou `null` si aucun
 * item de NAV_ITEMS ne correspond OU si l'item correspondant n'a pas de `module` — ajouté le
 * 2026-09-29 (demande utilisateur : "Im Modul 'Hero Video' es soll möglich sein Hintergrund
 * Bilder pro Modul (außer in der Kategorie Verwaltung) hochzuladen") pour qu'AppLayout.tsx
 * sache quelle image de fond (ArrierePlanModule) afficher pour la page courante. AUCUN item du
 * groupe "administration" ne renseigne `module` (vérifié sur l'ensemble de NAV_ITEMS) : ce
 * filtre exclut donc automatiquement toute la catégorie Verwaltung, exactement comme demandé,
 * sans avoir besoin d'un test de groupe séparé. Même logique de correspondance par préfixe-le-
 * plus-long que `getGroupForPath` ci-dessus.
 */
// eslint-disable-next-line react-refresh/only-export-components -- voir commentaire GROUP_ORDER
export function getModuleForPath(pathname: string): string | null {
  return besterItem(NAV_ITEMS, pathname)?.module ?? null;
}

/**
 * Logique de navigation partagée entre `Sidebar` (desktop) et `MobileNavDrawer` (mobile) — un
 * seul et même calcul d'item actif / de notifications par module / de groupement par rôle,
 * plutôt que de le dupliquer dans les deux composants (source d'incohérences garantie sinon,
 * ex. un item marqué actif sur desktop mais pas sur mobile).
 */
// eslint-disable-next-line react-refresh/only-export-components -- voir commentaire GROUP_ORDER
export function useSidebarNav() {
  const user = useAuthStore((s) => s.user);
  const location = useLocation();

  // Point d'activité par module (ajouté le 2026-09-16, demande utilisateur : "Für die Sidebar,
  // es soll ein zeichen ... geben, der hinweist dass es neuigkeiten bei dem Modul gibt") :
  // dérivé des notifications non lues dont `lien` commence par le `to` de l'item — même
  // comparaison de préfixe que isItemActive ci-dessous, donc jamais deux items à la fois pour
  // un même lien (ex. "/cotisations" n'allume jamais "/cotisations/en-attente"). Cloche et point
  // partagent le même état "lu" côté backend (voir hooks/useNotifications) : marquer un module
  // comme visité fait baisser le badge de la cloche avec lui, un seul état de lecture.
  const notificationsNonLues = useNotificationsNonLues().data?.results ?? [];
  const marquerLuesPrefixeMutation = useMarquerLuesPrefixe();

  // Phase D (ajoutée le 2026-09-23) : accès effectif aux 13 pages de gestion pilotées par la
  // matrice (item.pageSlug) — voir NAV_ITEMS ci-dessus et RequireRole pour l'équivalent côté
  // route. L'Administrateur App n'attend jamais cette requête (accès hartcodé, comme
  // RequireRole) ; pendant le chargement, un item `pageSlug` reste masqué plutôt que affiché
  // puis retiré au premier rendu (même logique prudente que RequireRole : jamais laisser
  // entrevoir une page finalement inaccessible).
  const estSuperAdmin = user?.role === "super_admin";
  const { data: mesAcces, isLoading: chargementAcces } = useMesAcces();

  function aAccesPage(item: NavItem): boolean {
    if (!item.pageSlug) return true;
    if (estSuperAdmin) return true;
    if (chargementAcces) return false;
    if (item.nurSchreiben) return mesAcces?.[item.pageSlug] === "lecture_ecriture";
    return pageEstAccessible(mesAcces?.[item.pageSlug]);
  }

  // Bug corrigé le 2026-09-28 (retour utilisateur : masquer un module dans l'admin Django
  // "ModuleVisibiliteMembre" restait sans effet) — voir docstring NavItem.module et le modèle
  // backend ModuleVisibiliteMembre : ce réglage ne s'applique QU'AU rôle système "Membre Normal"
  // (`user.role === "membre"`), jamais à un rôle supérieur, qui garde toujours accès à ses
  // modules quel que soit ce toggle. Défaut visible (`?? true`) tant que la requête charge ou
  // qu'aucune ligne n'existe pour ce module — même défaut que le backend (`existantes.get(m,
  // True)`), donc pas de "flash puis masquage" à l'affichage initial.
  const { data: visibiliteEffective } = useVisibiliteEffective();

  function moduleEstVisible(item: NavItem): boolean {
    if (!item.module) return true;
    if (user?.role !== "membre") return true;
    return visibiliteEffective?.[item.module] ?? true;
  }

  const visibleItems = NAV_ITEMS.filter(
    (item) =>
      (hasRoleAtLeast(user, item.minRoleLevel ?? 1) ||
        (item.oderSeite !== undefined && pageEstAccessible(mesAcces?.[item.oderSeite]))) &&
      aAccesPage(item) &&
      moduleEstVisible(item),
  );

  // Le seul item réellement actif pour le pathname courant — voir docstring de module (bug
  // "/boutique" + "/boutique/commandes" tous les deux surlignés). Parmi tous les items dont le
  // `to` correspond (égal, ou préfixe de segment), on ne retient que le plus long, donc le plus
  // spécifique : "/boutique/commandes" gagne sur "/boutique" quand les deux correspondent, mais
  // "/boutique" reste actif sur une sous-page sans item dédié (ex. "/boutique/panier"), puisqu'il
  // est alors seul candidat.
  const activeTo = besterItem(visibleItems, location.pathname)?.to ?? null;

  function isItemActive(item: NavItem): boolean {
    return item.to === activeTo;
  }

  /** Präfixe des Menüpunkts, zu denen es ungelesene Benachrichtigungen gibt. */
  function praefixeMitSignal(item: NavItem): string[] {
    return praefixeVon(item).filter((p) =>
      notificationsNonLues.some((n) => n.lien === p || n.lien.startsWith(`${p}/`)),
    );
  }

  function itemALeSignal(item: NavItem): boolean {
    return praefixeMitSignal(item).length > 0;
  }

  function handleClicItem(item: NavItem) {
    // Ne déclenche l'appel que si un point est effectivement affiché — inutile de solliciter
    // le backend à chaque clic de navigation ordinaire.
    for (const praefix of praefixeMitSignal(item)) {
      marquerLuesPrefixeMutation.mutate(praefix);
    }
  }

  // Groupes non vides, dans l'ordre fixe GROUP_ORDER, chacun sachant s'il contient la page
  // active — sert uniquement à mettre l'en-tête (ou le bouton-icône en mode rail) en évidence,
  // jamais à forcer le dépli (voir docstring : la préférence de repli de l'utilisateur reste
  // toujours prioritaire).
  const groups: SidebarNavGroup[] = GROUP_ORDER.map((key) => {
    let items = visibleItems.filter((item) => item.group === key);
    let subgroups: SidebarNavSubgroup[] = [];
    if (key === "administration") {
      subgroups = SUBGROUP_ORDER.map((subKey) => {
        const order = ADMIN_SUBGROUPS[subKey];
        const subItems = items
          .filter((item) => order.includes(item.to))
          .sort((a, b) => order.indexOf(a.to) - order.indexOf(b.to));
        return {
          key: subKey,
          items: subItems,
          hasActiveItem: subItems.some(isItemActive),
          hasSignal: subItems.some(itemALeSignal),
        };
      }).filter((sub) => sub.items.length > 0);
      // Einträge ohne Untergruppe (sollte nicht vorkommen) bleiben am Ende erhalten.
      const zugeordnet = new Set(subgroups.flatMap((sub) => sub.items.map((i) => i.to)));
      items = [
        ...subgroups.flatMap((sub) => sub.items),
        ...items.filter((i) => !zugeordnet.has(i.to)),
      ];
    }
    return {
      key,
      items,
      subgroups,
      hasActiveItem: items.some(isItemActive),
      hasSignal: items.some(itemALeSignal),
    };
  }).filter((group) => group.items.length > 0);

  return { visibleItems, groups, isItemActive, itemALeSignal, handleClicItem };
}

/** Lien de navigation avec icône, libellé et point d'activité — toujours avec libellé visible
 * (jamais en mode icône seule + tooltip `title`, contrairement à l'ancienne version : ce rendu
 * sert désormais à la fois à l'accordéon déplié, au flyout d'un groupe replié et au tiroir
 * mobile, qui ont tous la place d'afficher le texte). */
function NavItemLink({
  item,
  active,
  signale,
  onNavigate,
}: {
  item: NavItem;
  active: boolean;
  signale: boolean;
  onNavigate: () => void;
}) {
  const { t } = useTranslation("common");
  const Icon = item.icon;
  // Zähler „offene Auffälligkeiten“ nur am Eintrag „Aktivität“ (und nur für App-Admins).
  // Die Abfrage teilt sich ihren Schlüssel mit allen Einträgen: Wert nur am Eintrag „Aktivität“ nutzen.
  const istAktivitaet = item.to === "/admin/aktivitaet";
  const offen = useOffeneAuffaelligkeiten(istAktivitaet).data ?? 0;
  const zaehler = istAktivitaet ? offen : 0;
  return (
    <Link
      to={item.to}
      data-tour={item.to}
      onClick={onNavigate}
      aria-current={active ? "page" : undefined}
      className={`flex items-center gap-3 rounded-cid px-3 py-2 text-sm transition ${
        active ? "bg-ca font-semibold text-white" : "text-white/70 hover:bg-white/5"
      }`}
    >
      <span className="relative shrink-0">
        <Icon size={18} />
        {signale && (
          <span
            className="absolute -right-1 -top-1 h-2.5 w-2.5 rounded-full bg-amber-300 shadow-[0_0_0_2px_var(--color-cad),0_0_6px_2px_rgba(252,211,77,0.7)]"
            aria-label={t("nav.point_activite", { module: t(item.labelKey) })}
            role="status"
          />
        )}
      </span>
      {/* Lange Namen (z. B. „Mitgliedschaftskampagnen“) brechen um statt abgeschnitten zu werden. */}
      <span className="min-w-0 flex-1 break-words leading-snug [hyphens:auto]">
        {t(item.labelKey)}
      </span>
      {zaehler > 0 && (
        <span
          className="shrink-0 rounded-full bg-white px-2 py-0.5 text-[11px] font-semibold text-ca"
          aria-label={t("nav.offene_auffaelligkeiten", { count: zaehler })}
        >
          {zaehler}
        </span>
      )}
    </Link>
  );
}

/** Punkt "Neuigkeit" an Gruppen-/Untergruppen-Überschriften (gleiche Optik wie am Eintrag). */
function SignalDot({ label }: { label: string }) {
  return (
    <span
      role="status"
      aria-label={label}
      className="inline-block h-2 w-2 shrink-0 rounded-full bg-amber-300 shadow-[0_0_0_2px_var(--color-cad),0_0_6px_2px_rgba(252,211,77,0.7)]"
    />
  );
}

/** Einträge einer Gruppe: bei Gruppen mit Untergruppen unter einklappbaren Zwischenüberschriften
 * (`collapsible`) bzw. festen Überschriften im Flyout des Icon-Modus. */
function GroupItems({
  group,
  isItemActive,
  itemALeSignal,
  onNavigate,
  collapsible,
}: {
  group: SidebarNavGroup;
  isItemActive: (item: NavItem) => boolean;
  itemALeSignal: (item: NavItem) => boolean;
  onNavigate: (item: NavItem) => void;
  collapsible: boolean;
}) {
  const { t } = useTranslation("common");
  const collapsedSubgroups = useUiStore((s) => s.collapsedSubgroups);
  const toggleSubgroup = useUiStore((s) => s.toggleSubgroup);

  const renderItem = (item: NavItem) => (
    <NavItemLink
      key={item.to}
      item={item}
      active={isItemActive(item)}
      signale={itemALeSignal(item)}
      onNavigate={() => onNavigate(item)}
    />
  );

  if (group.subgroups.length === 0) return <>{group.items.map(renderItem)}</>;

  return (
    <>
      {group.subgroups.map((sub) => {
        const expanded = !collapsible || !collapsedSubgroups[sub.key];
        const label = t(SUBGROUP_LABEL_KEYS[sub.key]);
        const titleClass = `flex min-w-0 items-center gap-2 truncate ${
          sub.hasActiveItem ? "text-white/70" : "text-white/40"
        }`;
        return (
          <div key={sub.key} className="pt-1">
            {collapsible ? (
              <button
                type="button"
                onClick={() => toggleSubgroup(sub.key)}
                aria-expanded={expanded}
                className="flex w-full items-center justify-between rounded-cid px-3 py-1 pl-4 text-[11px] font-medium tracking-wide transition hover:text-white/70"
              >
                <span className={titleClass}>
                  <span className="truncate">{label}</span>
                  {sub.hasSignal && (
                    <SignalDot label={t("nav.point_activite", { module: label })} />
                  )}
                </span>
                <IconChevronDown
                  size={12}
                  className={`shrink-0 text-white/40 transition-transform ${
                    expanded ? "" : "-rotate-90"
                  }`}
                />
              </button>
            ) : (
              <div className="px-2 pb-0.5 pt-1 text-[11px] font-medium text-white/40">
                <span className={titleClass}>
                  <span className="truncate">{label}</span>
                  {sub.hasSignal && (
                    <SignalDot label={t("nav.point_activite", { module: label })} />
                  )}
                </span>
              </div>
            )}
            {expanded && <div className="space-y-1">{sub.items.map(renderItem)}</div>}
          </div>
        );
      })}
    </>
  );
}

/** Accordéon groupé (libellés visibles) — mode déplié de `Sidebar` ET tiroir mobile
 * (`MobileNavDrawer`), d'où son export : même logique de dépli/repli par groupe (uiStore), donc
 * mieux vaut un seul composant que deux implémentations qui pourraient diverger. */
export function NavAccordionList({
  groups,
  isItemActive,
  itemALeSignal,
  onNavigate,
}: {
  groups: SidebarNavGroup[];
  isItemActive: (item: NavItem) => boolean;
  itemALeSignal: (item: NavItem) => boolean;
  onNavigate: (item: NavItem) => void;
}) {
  const { t } = useTranslation("common");
  const collapsedGroups = useUiStore((s) => s.collapsedGroups);
  const toggleGroup = useUiStore((s) => s.toggleGroup);

  return (
    <>
      {groups.map((group) => {
        const expanded = !collapsedGroups[group.key];
        return (
          <div key={group.key} className="pt-1 first:pt-0">
            <button
              type="button"
              onClick={() => toggleGroup(group.key)}
              data-tour={`gruppe-${group.key}`}
              className={`flex w-full items-center justify-between rounded-cid px-3 py-1.5 text-[11px] font-semibold uppercase tracking-wide transition hover:text-white/70 ${
                // Repliée mais contenant la page active : en-tête mis en évidence plutôt que
                // forcer l'ouverture (voir docstring) — reste un simple repère visuel.
                group.hasActiveItem ? "text-white/70" : "text-white/40"
              }`}
            >
              <span className="flex min-w-0 items-center gap-2">
                <span className="truncate">{t(GROUP_LABEL_KEYS[group.key])}</span>
                {group.hasSignal && !expanded && (
                  <SignalDot
                    label={t("nav.point_activite", { module: t(GROUP_LABEL_KEYS[group.key]) })}
                  />
                )}
              </span>
              <IconChevronDown
                size={14}
                className={`shrink-0 transition-transform ${expanded ? "" : "-rotate-90"}`}
              />
            </button>
            {expanded && (
              <div className="space-y-1">
                <GroupItems
                  group={group}
                  isItemActive={isItemActive}
                  itemALeSignal={itemALeSignal}
                  onNavigate={onNavigate}
                  collapsible
                />
              </div>
            )}
          </div>
        );
      })}
    </>
  );
}

/** Bouton-icône d'un groupe en mode rail (replié) + son flyout — voir docstring de module. Ouvert
 * au clic (jamais au survol seul : plus fiable au trackpad/tactile et bien plus simple à tester
 * qu'un délai d'ouverture/fermeture au survol), fermé au clic extérieur, sur Échap, ou après
 * avoir suivi un lien.
 *
 * Bug corrigé le 2026-09-22 (retour utilisateur : "Wenn die Side zugeklappt ist und ich auf einem
 * Icon der Gruppen Klicke, passiert nichts") : le flyout s'ouvrait bien (état React, DOM, tests —
 * tout confirmait un clic fonctionnel), mais restait invisible en production. Cause : `<aside>`
 * (voir Sidebar ci-dessous) porte `overflow-hidden` depuis l'introduction du rail repliable, pour
 * contenir sa propre transition de largeur — un flyout `absolute left-full` (donc positionné hors
 * de la boîte de 64px du rail) se retrouvait rogné par cet ancêtre, invisible malgré un rendu DOM
 * correct. D'où son passage en portail (`createPortal` vers `document.body`) avec des coordonnées
 * `fixed` calculées depuis `getBoundingClientRect()` du bouton — s'affranchit de tout ancêtre à
 * `overflow`/`z-index` limité, comme un flyout de VS Code ou de Slack. */
function RailGroupButton({
  group,
  isItemActive,
  itemALeSignal,
  onNavigate,
}: {
  group: SidebarNavGroup;
  isItemActive: (item: NavItem) => boolean;
  itemALeSignal: (item: NavItem) => boolean;
  onNavigate: (item: NavItem) => void;
}) {
  const { t } = useTranslation("common");
  const [ouvert, setOuvert] = useState(false);
  // Coordonnées écran du flyout portalé — recalculées à chaque ouverture (voir alterner
  // ci-dessous) : le rail est en h-screen sans défilement propre (voir Sidebar), sa position ne
  // bouge donc pas pendant qu'un flyout reste ouvert.
  const [position, setPosition] = useState<{ top: number; left: number } | null>(null);
  const boutonRef = useRef<HTMLButtonElement>(null);
  const flyoutRef = useRef<HTMLDivElement>(null);
  const GroupIcon = GROUP_ICONS[group.key];
  const label = t(GROUP_LABEL_KEYS[group.key]);

  useEffect(() => {
    if (!ouvert) return undefined;
    function surClicExterieur(e: MouseEvent) {
      const cible = e.target as Node;
      // Le flyout vit désormais dans un portail (document.body), donc hors de l'arbre DOM du
      // bouton : un clic à l'intérieur du flyout doit aussi compter comme "à l'intérieur",
      // sans quoi il se refermerait avant même qu'un lien ait pu être suivi.
      if (boutonRef.current?.contains(cible) || flyoutRef.current?.contains(cible)) {
        return;
      }
      setOuvert(false);
    }
    function surTouche(e: KeyboardEvent) {
      if (e.key === "Escape") setOuvert(false);
    }
    document.addEventListener("mousedown", surClicExterieur);
    document.addEventListener("keydown", surTouche);
    return () => {
      document.removeEventListener("mousedown", surClicExterieur);
      document.removeEventListener("keydown", surTouche);
    };
  }, [ouvert]);

  function alterner() {
    if (!ouvert) {
      const rect = boutonRef.current?.getBoundingClientRect();
      if (rect) setPosition({ top: rect.top, left: rect.right + 8 });
    }
    setOuvert((o) => !o);
  }

  return (
    <div className="relative w-full">
      <button
        ref={boutonRef}
        type="button"
        onClick={alterner}
        title={label}
        aria-label={label}
        aria-haspopup="menu"
        aria-expanded={ouvert}
        className={`flex w-full items-center justify-center rounded-cid p-2.5 transition ${
          group.hasActiveItem
            ? "bg-white/10 text-white"
            : "text-white/60 hover:bg-white/5 hover:text-white"
        }`}
      >
        <span className="relative">
          <GroupIcon size={20} />
          {group.hasSignal && (
            <span
              role="status"
              aria-label={t("nav.point_activite", { module: label })}
              className="absolute -right-1 -top-1 h-2.5 w-2.5 rounded-full bg-amber-300 shadow-[0_0_0_2px_var(--color-cad),0_0_6px_2px_rgba(252,211,77,0.7)]"
            />
          )}
        </span>
      </button>
      {ouvert &&
        position &&
        createPortal(
          <div
            ref={flyoutRef}
            role="menu"
            aria-label={label}
            style={{ top: position.top, left: position.left }}
            className="thin-scrollbar fixed z-20 max-h-[70vh] w-56 space-y-1 overflow-y-auto rounded-cid-lg border border-white/10 bg-sb p-2 shadow-lg"
          >
            <div className="px-2 pb-1 text-[11px] font-semibold uppercase tracking-wide text-white/40">
              {label}
            </div>
            <GroupItems
              group={group}
              isItemActive={isItemActive}
              itemALeSignal={itemALeSignal}
              collapsible={false}
              onNavigate={(item) => {
                onNavigate(item);
                setOuvert(false);
              }}
            />
          </div>,
          document.body,
        )}
    </div>
  );
}

export default function Sidebar() {
  const { t } = useTranslation("common");
  const collapsed = useUiStore((s) => s.sidebarCollapsed);
  const toggleSidebar = useUiStore((s) => s.toggleSidebar);
  const { groups, isItemActive, itemALeSignal, handleClicItem } = useSidebarNav();

  return (
    // hidden lg:flex (ajouté le 2026-09-22) : sous 1024px, la navigation passe par
    // MobileNavDrawer (tiroir plein écran depuis le bouton menu de AppLayout) plutôt que cette
    // sidebar persistante, qui prendrait une largeur disproportionnée sur un écran de téléphone.
    <aside
      className={`glass-sidebar hidden h-screen flex-col overflow-hidden bg-sb text-white/90 transition-[width] duration-200 lg:flex ${
        collapsed ? "w-16" : "w-64"
      }`}
    >
      <div className="flex items-center gap-2 px-4 py-5">
        {!collapsed && (
          <>
            {/* Point 9 (2026-10-06) : clic sur le logo -> Startseite "/", session conservée. */}
            <Link
              to="/"
              aria-label={t("action.accueil")}
              className="flex min-w-0 flex-1 items-center gap-2"
            >
              <BrandLogo className="h-9 w-9" />
              <span className="flex-1 truncate text-sm font-semibold">Clubistes in DE</span>
            </Link>
          </>
        )}
        <button
          type="button"
          onClick={toggleSidebar}
          aria-label={t(collapsed ? "action.deplier_sidebar" : "action.replier_sidebar")}
          className={`shrink-0 rounded-cid p-1.5 text-white/60 transition hover:bg-white/10 hover:text-white ${
            collapsed ? "mx-auto" : ""
          }`}
        >
          {collapsed ? <IconChevronRight size={18} /> : <IconChevronLeft size={18} />}
        </button>
      </div>
      <nav
        className={
          collapsed
            ? // Rail : au plus GROUP_ORDER.length boutons (4 aujourd'hui) — tient toujours dans
              // la hauteur de l'écran, donc pas d'overflow-y-auto ici : un ancêtre qui défile
              // rognerait le flyout positionné en absolute (voir RailGroupButton).
              "flex flex-1 flex-col items-center gap-1 px-2 py-1"
            : // overflow-y-auto + min-h-0 : le nombre de modules a fini par dépasser la hauteur
              // de l'écran (bug remonté en test manuel — la sidebar sombre s'arrêtait avant la
              // fin des items, qui continuaient sur le fond clair de la page). Sans min-h-0, un
              // enfant flex-1 ne se contracte jamais en dessous de son contenu, donc
              // overflow-y-auto n'avait aucun effet. thin-scrollbar (index.css) remplace la
              // scrollbar native épaisse par la fine scrollbar déjà prévue dans le mockup
              // (.sb::-webkit-scrollbar) mais jamais reprise ici jusqu'ici — retour utilisateur
              // du 2026-09-22 ("Die Sidebar mit der Scrollbar stört mich").
              "thin-scrollbar min-h-0 flex-1 space-y-1 overflow-y-auto px-2"
        }
      >
        {collapsed ? (
          groups.map((group) => (
            <RailGroupButton
              key={group.key}
              group={group}
              isItemActive={isItemActive}
              itemALeSignal={itemALeSignal}
              onNavigate={handleClicItem}
            />
          ))
        ) : (
          <NavAccordionList
            groups={groups}
            isItemActive={isItemActive}
            itemALeSignal={itemALeSignal}
            onNavigate={handleClicItem}
          />
        )}
      </nav>
    </aside>
  );
}

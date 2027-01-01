/**
 * Types partagés — module notifications (miroir de
 * apps.notifications.models/serializers côté backend, Phase 2B).
 */

export type TypeNotification =
  | "bienvenue"
  | "paiement_confirme"
  | "relance_cotisation"
  | "zahlungshinweis"
  | "zahlungsverbindung"
  | "evenement_invitation"
  | "evenement_rappel"
  | "boutique_commande_confirmee"
  | "boutique_commande_expediee"
  | "vote_ouverture"
  | "vote_resultats"
  | "message_prive_recu"
  // Ajoutés le 2026-09-16 (demande utilisateur : "Baue notification wo du siehst, dass es
  // Sinn macht") — voir backend/apps/notifications/models.py TypeNotification.
  | "adhesion_campagne_publiee"
  | "adhesion_justificatif_valide"
  | "adhesion_justificatif_refuse"
  | "adhesion_souscription_annulee"
  | "evenement_annule"
  | "boutique_commande_annulee"
  | "communaute_reponse_forum"
  // Ajoutés le 2026-09-16 (retour utilisateur : "Es soll bei allen Admin Modulen aber auch
  // bei Messaging und Austausch Modulen funktionieren") — voir backend/apps/notifications/
  // models.py TypeNotification pour le détail des 6 nouveaux points d'intégration.
  | "adhesion_justificatif_soumis"
  | "accounts_nouvelle_inscription"
  | "cotisation_paiement_attente"
  | "boutique_nouvelle_commande"
  | "communaute_message_groupe"
  | "communaute_commentaire_fil"
  // Ajouté le 2026-09-29 (demande utilisateur : "'@'-Erwähnungen auf weitere Module wie
  // Forum/Neuigkeiten ausweiten und mit echten Benachrichtigungen versehen") — voir
  // backend/apps/notifications/models.py TypeNotification.COMMUNAUTE_MENTION. Comme les
  // autres types ci-dessus, `titre`/`message` sont déjà des chaînes complètes fournies par le
  // backend (voir apps.communaute.notifications.notifier_mentions) : NotificationBell.tsx les
  // affiche telles quelles, sans mapping icône/libellé par type côté frontend (aucun des
  // types existants n'en a un).
  | "communaute_mention"
  | "communaute_info_importante"
  // Ajoutés le 2026-10-14 (Release 19, Kalender) — voir backend TypeNotification.KALENDER_*.
  | "kalender_einladung"
  | "kalender_vorschlag"
  | "kalender_aenderung"
  | "kalender_antwort"
  | "kalender_dienst"
  | "kalender_umfrage"
  | "kalender_sitzung"
  | "region_veranstaltung"
  // Ajouté le 2026-10-14 (Release 22) — alarmes du journal d'activité (App Admin).
  | "aktivitaet_auffaelligkeit"
  // Beitragsaktionen : Erinnerungen (Frist bald, Ziel fast erreicht) — Titel/Text kommen fertig
  // vom Backend (apps.cotisations.aktions_erinnerungen).
  | "aktion_frist"
  | "aktion_ziel";

export interface Notification {
  id: string;
  type_notification: TypeNotification;
  titre: string;
  message: string;
  lien: string;
  lu: boolean;
  created_at: string;
}

/**
 * Modules pouvant chacun activer/désactiver leurs emails de notification — miroir de
 * backend/apps/notifications/models.py MODULES_NOTIFIABLES (ajouté le 2026-09-19, demande
 * utilisateur : "Die Mail benachrichtigung muss vom App Admin verwaltbar sein... pro Modul").
 * "accounts" en est volontairement absent (emails de sécurité/cycle de vie du compte, jamais
 * désactivables par ce paramétrage — voir docstring de module côté backend).
 */
export const MODULES_NOTIFIABLES = [
  "membres",
  "cotisations",
  "adhesions",
  "evenements",
  "boutique",
  "vote",
  "communaute",
  "kalender",
  "aktivitaet",
] as const;

export type ModuleNotifiable = (typeof MODULES_NOTIFIABLES)[number];

export type ParametresNotification = {
  [K in ModuleNotifiable as `email_${K}`]: boolean;
} & {
  /** Einzelne E-Mail-Anlässe ; gespeichert werden sie als { id: an/aus }. */
  anlaesse: MailAnlass[];
  /** Heute versendete E-Mails, `null` wenn der Zähler nicht erreichbar ist. */
  mails_heute: number | null;
  modifie_par: string | null;
  updated_at: string;
};
/** Immer per E-Mail, nur an Personen ohne Push und Telegram, oder nur in der App. */
export const MAIL_MODI = ["immer", "ohne_push", "app"] as const;
export type MailModus = (typeof MAIL_MODI)[number];
export interface MailAnlass {
  id: string;
  modul: string;
  modus: MailModus;
}
export type ParametresNotificationAenderung = Partial<
  Omit<ParametresNotification, "anlaesse" | "mails_heute">
> & { anlaesse?: Record<string, MailModus> };

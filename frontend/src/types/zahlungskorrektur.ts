/** Teilzahlungen und Korrekturen (backend/apps/cotisations/korrektur_views.py). */
export type KorrekturQuelle = "cotisation" | "commande";

export type KorrekturAktion =
  "zuruecksetzen" | "erstattet" | "storniert" | "angaben" | "teilzahlung";

export interface ZahlungsZiel {
  quelle: KorrekturQuelle;
  objekt: string;
}

export interface Teilzahlung {
  id: string;
  betrag: string;
  datum: string;
  mode_paiement: string;
  notiz: string;
  erfasst_von_name: string;
  created_at: string;
  storniert_am: string | null;
}

export interface TeilzahlungPayload extends ZahlungsZiel {
  betrag: string;
  datum: string;
  mode_paiement: string;
  notiz: string;
}

/** Was die Korrektur zurücknimmt ; `zurueck: false` = schon genutzt, bleibt so. */
export interface KorrekturFolge {
  art: string;
  name: string;
  zurueck: boolean;
}

export interface KorrekturPayload extends ZahlungsZiel {
  aktion: KorrekturAktion;
  begruendung: string;
  erhalten?: string | null;
  neu_betrag?: string | null;
  neu_datum?: string | null;
  neu_mode?: string;
  teilzahlung?: string | null;
}

export interface Zahlungskorrektur {
  id: string;
  quelle: KorrekturQuelle;
  objekt_id: string;
  membre_name: string;
  bezeichnung: string;
  aktion: KorrekturAktion;
  begruendung: string;
  erhalten: string | null;
  neu_betrag: string | null;
  neu_datum: string | null;
  neu_mode: string;
  teilzahlung_betrag: string | null;
  vorher: { statut: string; betrag: string; datum: string | null; mode_paiement: string };
  folgen: KorrekturFolge[];
  status: "offen" | "genehmigt" | "abgelehnt" | "zurueckgezogen";
  beantragt_von_name: string;
  created_at: string;
  entschieden_von_name: string;
  entschieden_am: string | null;
  entscheidung_grund: string;
  /** Eigene Bestätigung binnen 24 Stunden zurückgenommen, ohne zweite Person. */
  sofort?: boolean;
  eigene: boolean;
  darf_entscheiden: boolean;
}

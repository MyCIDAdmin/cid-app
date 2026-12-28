/** Zahlungserinnerungen, Hinweise von Hand, Bank- und PayPal-Daten (backend/apps/cotisations). */
export type HinweisQuelle = "cotisation" | "commande" | "tippspiel";

export type ErinnerungsArt =
  "adhesion" | "evenement" | "projet" | "autre" | "autre_libre" | "don" | "boutique" | "tippspiel";

export interface ErinnerungsRegel {
  art: ErinnerungsArt;
  aktiv: boolean;
  faellig_tage: number;
  tage_vor: number[];
  tage_nach: number[];
  updated_at: string;
}

export type ErinnerungsRegelPatch = Partial<Omit<ErinnerungsRegel, "art" | "updated_at">>;

export type HinweisErgebnis = "gesendet" | "gesperrt" | "kein_kontakt" | "nicht_offen";

export interface Zahlungshinweis {
  id: string;
  objekt_id: string;
  automatisch: boolean;
  tage_offset: number | null;
  nachricht: string;
  in_app: boolean;
  mail_status: "geplant" | "gesendet" | "fehler" | "aus" | "keine_adresse";
  gesendet_am: string;
  gesendet_von_name: string;
}

export interface HinweisSendenPayload {
  quelle: HinweisQuelle;
  objekte: string[];
  nachricht: string;
}

/** Was Mitglieder zum Bezahlen sehen. */
export interface Zahlungsdaten {
  kontoinhaber: string;
  iban: string;
  bic: string;
  bank: string;
  paypal_email: string;
  paypal_hinweis_de: string;
  paypal_hinweis_fr: string;
  /** Adresse des hochgeladenen QR-Bilds, leer ohne Bild. */
  qr_bank_url: string;
  qr_paypal_url: string;
}

export type QrArt = "bank" | "paypal";

export interface Zahlungsverbindung extends Zahlungsdaten {
  paypal_modus: "sandbox" | "live";
  paypal_client_id: string;
  paypal_webhook_id: string;
  paypal_secret_gesetzt: boolean;
  /** Woher die Zugangsdaten gerade kommen: App, Server (Umgebungsvariablen) oder gar nicht. */
  paypal_quelle: "app" | "server" | "fehlt";
  updated_at: string;
}

export type ZahlungsverbindungPatch = Partial<
  Omit<
    Zahlungsverbindung,
    "paypal_secret_gesetzt" | "paypal_quelle" | "qr_bank_url" | "qr_paypal_url" | "updated_at"
  >
> & { paypal_client_secret?: string; paypal_secret_loeschen?: boolean };

export interface PayPalTest {
  ok: boolean;
  modus: "sandbox" | "live";
  fehler: string;
}

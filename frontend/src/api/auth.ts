import { apiClient } from "./client";
import { type CidUser, sitzungsKopf, type UiPraeferenzen } from "../store/authStore";
import { getDeviceId } from "../utils/deviceId";
import { passkeyAbfragen, passkeyErstellen, type PasskeyOptionen } from "../utils/webauthn";

export interface LoginResponse {
  requires_2fa?: boolean;
  login_ticket?: string;
  totp_available?: boolean;
  access?: string;
  refresh?: string;
  user?: CidUser;
}

export async function login(email: string, password: string): Promise<LoginResponse> {
  // task #218 (2026-09-24) : `device_id` permet au backend de terminer toute session encore
  // active sur ce même appareil — voir utils/deviceId.ts.
  const { data } = await apiClient.post<LoginResponse>(
    "/auth/login/",
    {
      email,
      password,
      device_id: getDeviceId(),
    },
    sitzungsKopf(),
  );
  return data;
}

export async function sendOtp(loginTicket: string): Promise<void> {
  await apiClient.post("/auth/2fa/send-otp/", { login_ticket: loginTicket });
}

export async function verify2FA(
  loginTicket: string,
  method: "totp" | "email_otp",
  code: string,
): Promise<LoginResponse> {
  const { data } = await apiClient.post<LoginResponse>(
    "/auth/2fa/verify/",
    {
      login_ticket: loginTicket,
      method,
      code,
    },
    sitzungsKopf(),
  );
  return data;
}

export async function fetchMe(): Promise<CidUser> {
  const { data } = await apiClient.get<CidUser>("/auth/me/");
  return data;
}

/**
 * Payload complet AHM-50 (mockup #sc-register) — au-delà du compte de
 * connexion, la fiche Membre (identité, CIN, contact, adresse en
 * Allemagne) est saisie dès l'inscription ; voir RegisterSerializer.
 */
export interface RegisterPayload {
  email: string;
  password: string;
  langue_preferee: "fr" | "de" | "ar";
  consentement_rgpd: true;
  volljaehrig: true;
  prenom: string;
  nom: string;
  date_naissance: string;
  sexe?: "homme" | "femme" | "non_renseigne";
  // CIN redevenu optionnel côté frontend le 2026-09-28 (retour utilisateur, point 5) : ni CIN ni
  // passeport n'est requis isolément, mais le backend (RegisterSerializer.validate) exige qu'au
  // moins l'un des deux soit renseigné — voir le .refine() correspondant dans RegisterPage.tsx.
  cin?: string;
  passeport?: string;
  telephone: string;
  adresse_de: string;
  code_postal_de?: string;
  ville_de: string;
  land_de?: string;
  ville_origine_tn?: string;
  gouvernorat_tn?: string;
  /** Einladung ins Familienpaket (R35) : die E-Mail-Adresse muss zur Einladung passen. */
  einladung_token?: string;
  mensch?: MenschPruefung;
  website?: string;
}

/** Ergebnis der unsichtbaren Mensch-Prüfung, siehe utils/mensch.ts. */
export interface MenschPruefung {
  aufgabe: string;
  loesung: string;
}

export async function getMenschAufgabe(): Promise<{ aufgabe: string; bits: number }> {
  const { data } = await apiClient.get<{ aufgabe: string; bits: number }>("/auth/mensch/");
  return data;
}

/**
 * POST /auth/register/ (FDD §3.1, F-002, AHM-50). Crée le compte ET la
 * fiche Membre (statut en_attente), tous deux inactifs. L'étape suivante
 * est la confirmation du code reçu par email (confirmRegistration), qui
 * active le compte — aucune validation par RH/Admin.
 */
export async function register(payload: RegisterPayload): Promise<void> {
  await apiClient.post("/auth/register/", payload);
}

/** POST /auth/register/confirm/ — code à 6 chiffres reçu par email. */
export async function confirmRegistration(
  email: string,
  code: string,
): Promise<{ message: string }> {
  const { data } = await apiClient.post<{ message: string }>("/auth/register/confirm/", {
    email,
    code,
  });
  return data;
}

/** POST /auth/register/resend-code/ — réponse toujours générique (anti-énumération). */
export async function resendRegistrationCode(email: string): Promise<{ message: string }> {
  const { data } = await apiClient.post<{ message: string }>("/auth/register/resend-code/", {
    email,
  });
  return data;
}

/**
 * POST /auth/password-reset/ (FDD §3.1). Répond 200 avec un message
 * générique que l'email corresponde à un compte ou non (anti-énumération
 * côté backend) — rien à distinguer ici non plus.
 */
export async function requestPasswordReset(email: string): Promise<{ message: string }> {
  const { data } = await apiClient.post<{ message: string }>("/auth/password-reset/", { email });
  return data;
}

/** POST /auth/password-reset/confirm/ — jeton reçu par email, valide 1h, usage unique. */
export async function confirmPasswordReset(
  token: string,
  newPassword: string,
): Promise<{ message: string }> {
  const { data } = await apiClient.post<{ message: string }>("/auth/password-reset/confirm/", {
    token,
    new_password: newPassword,
  });
  return data;
}

/** Präferenzen speichern (Sprache, Anzeigemodus, Seitenleiste) — PATCH /auth/me/. */
export async function speicherePraeferenzen(payload: {
  langue_preferee?: "fr" | "de";
  ui_praeferenzen?: UiPraeferenzen;
}): Promise<CidUser> {
  const { data } = await apiClient.patch<CidUser>("/auth/me/", payload);
  return data;
}

export interface GeraeteSitzung {
  id: string;
  browser: string;
  os: string;
  ip_address: string | null;
  last_seen_at: string;
  created_at: string;
  is_current: boolean;
}

export interface GeraeteListe {
  max_devices: number;
  results: GeraeteSitzung[];
}

const deviceHeader = () => ({ headers: { "X-Device-Id": getDeviceId() } });

export async function fetchGeraete(): Promise<GeraeteListe> {
  const { data } = await apiClient.get<GeraeteListe>("/auth/sessions/", deviceHeader());
  return data;
}

export async function geraetAbmelden(id: string): Promise<void> {
  await apiClient.delete(`/auth/sessions/${id}/`);
}

export async function andereGeraeteAbmelden(): Promise<{ revoked: number }> {
  const { data } = await apiClient.post<{ revoked: number }>(
    "/auth/sessions/revoke-others/",
    {},
    deviceHeader(),
  );
  return data;
}

export async function passwortAendern(
  current_password: string,
  new_password: string,
): Promise<void> {
  await apiClient.post("/auth/password-change/", { current_password, new_password });
}

export interface TotpSetup {
  qr_code_base64: string;
  otpauth_url: string;
}

export async function fetchTotpStatus(): Promise<{ totp_enabled: boolean }> {
  const { data } = await apiClient.get<{ totp_enabled: boolean }>("/auth/2fa/totp/");
  return data;
}

export async function startTotpSetup(): Promise<TotpSetup> {
  const { data } = await apiClient.post<TotpSetup>("/auth/2fa/totp/");
  return data;
}

export async function confirmTotp(code: string): Promise<void> {
  await apiClient.post("/auth/2fa/totp/confirm/", { code });
}

export async function disableTotp(): Promise<void> {
  await apiClient.delete("/auth/2fa/totp/");
}

// --- Passkeys (Fingerabdruck / Gesicht / Geräte-PIN), siehe utils/webauthn.ts ---

export interface Passkey {
  id: string;
  name: string;
  created_at: string;
  last_used_at: string | null;
}

export async function fetchPasskeys(): Promise<Passkey[]> {
  const { data } = await apiClient.get<Passkey[]>("/auth/passkeys/");
  return data;
}

/** Richtet auf diesem Gerät einen Passkey ein (zeigt den Biometrie-Dialog des Geräts). */
export async function passkeyEinrichten(name: string): Promise<void> {
  const { data: optionen } = await apiClient.post<PasskeyOptionen>(
    "/auth/passkeys/register/options/",
  );
  const credential = await passkeyErstellen(optionen);
  await apiClient.post("/auth/passkeys/register/verify/", { credential, name });
}

export async function passkeyEntfernen(id: string): Promise<void> {
  await apiClient.delete(`/auth/passkeys/${id}/`);
}

/** Anmeldung per Passkey : kein Passwort, kein E-Mail-Code. */
export async function loginMitPasskey(): Promise<LoginResponse> {
  const { data } = await apiClient.post<{ challenge_id: string; options: PasskeyOptionen }>(
    "/auth/passkeys/login/options/",
  );
  const credential = await passkeyAbfragen(data.options);
  const { data: antwort } = await apiClient.post<LoginResponse>(
    "/auth/passkeys/login/verify/",
    {
      challenge_id: data.challenge_id,
      credential,
      device_id: getDeviceId(),
    },
    sitzungsKopf(),
  );
  return antwort;
}

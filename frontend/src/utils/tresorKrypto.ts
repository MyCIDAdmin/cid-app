/**
 * Verschlüsselung des Tresors, vollständig im Browser (WebCrypto). Der Server bekommt nur Chiffrat.
 *
 *   Tresorschlüssel  AES-256-GCM, zufällig ; verschlüsselt jeden Eintrag (Kennung des Eintrags als
 *                    Zusatzdaten, damit sich Inhalte nicht vertauschen lassen)
 *   Schlüsselpaar    RSA-OAEP-3072 je Person ; der private Teil liegt mit ihrem Tresor-Passwort
 *                    verschlüsselt beim Server (PBKDF2-SHA-256, 600 000 Runden)
 *   Code             160 Bit Zufall ; HKDF macht daraus einen Schlüssel für den Tresorschlüssel und
 *                    getrennt davon einen Nachweis, dass jemand den Code kennt
 */

const te = new TextEncoder();
const td = new TextDecoder();
const RUNDEN = 600_000;
const AES = { name: "AES-GCM", length: 256 } as const;
const RSA = { name: "RSA-OAEP", hash: "SHA-256" } as const;
type Bytes = Uint8Array<ArrayBuffer>;

export const zufall = (n: number): Bytes => crypto.getRandomValues(new Uint8Array(n));

export function b64(daten: ArrayBuffer | Bytes): string {
  let s = "";
  for (const x of new Uint8Array(daten)) s += String.fromCharCode(x);
  return btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}
export function unb64(text: string): Bytes {
  const s = atob(text.replace(/-/g, "+").replace(/_/g, "/"));
  return Uint8Array.from(s, (c) => c.charCodeAt(0));
}
const hex = (daten: ArrayBuffer) =>
  [...new Uint8Array(daten)].map((x) => x.toString(16).padStart(2, "0")).join("");

async function verschluesseln(schluessel: CryptoKey, daten: Bytes, zusatz: string) {
  const iv = zufall(12);
  const c = await crypto.subtle.encrypt(
    { name: "AES-GCM", iv, additionalData: te.encode(zusatz) },
    schluessel,
    daten,
  );
  return `${b64(iv)}.${b64(c)}`;
}

async function entschluesseln(schluessel: CryptoKey, iv: string, c: string, zusatz: string) {
  return new Uint8Array(
    await crypto.subtle.decrypt(
      { name: "AES-GCM", iv: unb64(iv), additionalData: te.encode(zusatz) },
      schluessel,
      unb64(c),
    ),
  );
}

// --- Tresorschlüssel und Einträge ---

export const neuerTresorschluessel = () =>
  crypto.subtle.generateKey(AES, true, ["encrypt", "decrypt"]);

const importTresorschluessel = (roh: Bytes) =>
  crypto.subtle.importKey("raw", roh, AES, true, ["encrypt", "decrypt"]);
const rohschluessel = async (k: CryptoKey): Promise<Bytes> =>
  new Uint8Array(await crypto.subtle.exportKey("raw", k));

export async function eintragVerschluesseln(k: CryptoKey, id: string, inhalt: object) {
  return `v1.${await verschluesseln(k, te.encode(JSON.stringify(inhalt)), `cid-tresor:${id}`)}`;
}
export async function eintragEntschluesseln<T>(k: CryptoKey, id: string, text: string): Promise<T> {
  const [, iv, c] = text.split(".");
  return JSON.parse(td.decode(await entschluesseln(k, iv, c, `cid-tresor:${id}`))) as T;
}

// --- Schlüsselpaar und Tresor-Passwort ---

export interface Schluesselpaar {
  oeffentlicher_schluessel: string;
  privater_schluessel: string;
}

async function ausPasswort(passwort: string, salz: Bytes, runden: number) {
  const basis = await crypto.subtle.importKey(
    "raw",
    te.encode(passwort.normalize("NFC")),
    "PBKDF2",
    false,
    ["deriveKey"],
  );
  return crypto.subtle.deriveKey(
    { name: "PBKDF2", hash: "SHA-256", salt: salz, iterations: runden },
    basis,
    AES,
    false,
    ["encrypt", "decrypt"],
  );
}

async function privatVerpacken(pkcs8: Bytes, passwort: string) {
  const salz = zufall(16);
  const k = await ausPasswort(passwort, salz, RUNDEN);
  return `v1.pbkdf2.${RUNDEN}.${b64(salz)}.${await verschluesseln(k, pkcs8, "cid-tresor-privat")}`;
}

async function privatOeffnen(text: string, passwort: string): Promise<Bytes> {
  const [, , runden, salz, iv, c] = text.split(".");
  const k = await ausPasswort(passwort, unb64(salz), Number(runden));
  return entschluesseln(k, iv, c, "cid-tresor-privat");
}

export async function neuesSchluesselpaar(passwort: string): Promise<Schluesselpaar> {
  const paar = await crypto.subtle.generateKey(
    { ...RSA, modulusLength: 3072, publicExponent: new Uint8Array([1, 0, 1]) },
    true,
    ["encrypt", "decrypt"],
  );
  const jwk = await crypto.subtle.exportKey("jwk", paar.publicKey);
  const pkcs8 = new Uint8Array(await crypto.subtle.exportKey("pkcs8", paar.privateKey));
  return {
    oeffentlicher_schluessel: jwk.n!,
    privater_schluessel: await privatVerpacken(pkcs8, passwort),
  };
}

/** Wirft bei falschem Passwort. */
export async function passwortWechseln(privat: string, alt: string, neu: string) {
  return privatVerpacken(await privatOeffnen(privat, alt), neu);
}

/** Tresorschlüssel für eine Person verpacken. */
export async function fuerPerson(k: CryptoKey, oeffentlich: string) {
  const ziel = await crypto.subtle.importKey(
    "jwk",
    { kty: "RSA", n: oeffentlich, e: "AQAB", alg: "RSA-OAEP-256", ext: true },
    RSA,
    false,
    ["encrypt"],
  );
  return `v1.rsa.${b64(await crypto.subtle.encrypt(RSA, ziel, await rohschluessel(k)))}`;
}

/** Tresor mit dem eigenen Passwort öffnen ; wirft bei falschem Passwort. */
export async function oeffnen(privat: string, verpackt: string, passwort: string) {
  const pkcs8 = await privatOeffnen(privat, passwort);
  const k = await crypto.subtle.importKey("pkcs8", pkcs8, RSA, false, ["decrypt"]);
  const roh = await crypto.subtle.decrypt(RSA, k, unb64(verpackt.split(".")[2]));
  return importTresorschluessel(new Uint8Array(roh));
}

/** Kurze Prüfzahl eines öffentlichen Schlüssels, zum Vergleichen am Telefon. */
export async function pruefzahl(oeffentlich: string) {
  const h = hex(await crypto.subtle.digest("SHA-256", te.encode(oeffentlich)));
  return h.slice(0, 20).toUpperCase().match(/.{4}/g)!.join(" ");
}

// --- Wiederherstellungscode ---

const ZEICHEN = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"; // ohne I, O, 0 und 1

export function neuerCode() {
  return [...zufall(32)]
    .map((x) => ZEICHEN[x & 31])
    .join("")
    .match(/.{4}/g)!
    .join("-");
}
export const codeNormal = (code: string) => code.toUpperCase().replace(/[^A-Z0-9]/g, "");
export const codeVollstaendig = (code: string) =>
  new RegExp(`^[${ZEICHEN}]{32}$`).test(codeNormal(code));

async function ausCode(code: string, zweck: string, bits: number): Promise<Bytes> {
  const basis = await crypto.subtle.importKey("raw", te.encode(codeNormal(code)), "HKDF", false, [
    "deriveBits",
  ]);
  return new Uint8Array(
    await crypto.subtle.deriveBits(
      { name: "HKDF", hash: "SHA-256", salt: te.encode("cid-tresor"), info: te.encode(zweck) },
      basis,
      bits,
    ),
  );
}
const codeSchluessel = async (code: string) =>
  crypto.subtle.importKey("raw", await ausCode(code, "schluessel", 256), AES, false, [
    "encrypt",
    "decrypt",
  ]);

export const nachweis = async (code: string) => hex((await ausCode(code, "nachweis", 256)).buffer);

export async function mitCodeVerpacken(k: CryptoKey, code: string) {
  return {
    notfall_schluessel: `v1.${await verschluesseln(await codeSchluessel(code), await rohschluessel(k), "cid-tresor-code")}`,
    notfall_hash: hex(await crypto.subtle.digest("SHA-256", await ausCode(code, "nachweis", 256))),
  };
}
export async function mitCodeOeffnen(verpackt: string, code: string) {
  const [, iv, c] = verpackt.split(".");
  return importTresorschluessel(
    await entschluesseln(await codeSchluessel(code), iv, c, "cid-tresor-code"),
  );
}

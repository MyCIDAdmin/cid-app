/** Verwendungszweck einer Zahlung — gleich berechnet wie `referenz_fuer` im Backend. */
export function zahlungsreferenz(cotisationId: string): string {
  return `CID-${cotisationId.replace(/-/g, "").slice(0, 8).toUpperCase()}`;
}

/**
 * Live-Verbindung öffnen (30.12.2026). Das Zugangstoken geht als Unterprotokoll mit und nicht mehr
 * in der Adresse : Adressen landen in Protokollen von Servern und Vorschaltdiensten.
 */
export function oeffneSocket(adresse: string, token: string): WebSocket {
  return new WebSocket(adresse, ["cid", token]);
}

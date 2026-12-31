/**
 * Bilder und Videos lassen sich nicht per Rechtsklick, langem Tippen oder Ziehen speichern (31.12.2026).
 * Herunterladen geht nur über einen Knopf, etwa bei Rechnungen. Ausnahme : `data-speichern-erlaubt`,
 * zum Beispiel der QR-Code zum Bezahlen, den man auf dem Handy aus der Galerie scannt.
 *
 * Das hält Gelegenheitsnutzer ab. Wer die Werkzeuge des Browsers kennt, kommt trotzdem an die Datei ;
 * dagegen steht das eingerechnete CID-Zeichen (backend communaute/wasserzeichen.py).
 */
const GESCHUETZT = "img, video, picture, [data-geschuetzt]";
const ERLAUBT = "[data-speichern-erlaubt], [contenteditable='true']";

function sperren(e: Event) {
  const ziel = e.target instanceof Element ? e.target : null;
  if (ziel?.closest(GESCHUETZT) && !ziel.closest(ERLAUBT)) e.preventDefault();
}

export function initBilderschutz(dokument: Document = document) {
  dokument.addEventListener("contextmenu", sperren);
  dokument.addEventListener("dragstart", sperren);
}

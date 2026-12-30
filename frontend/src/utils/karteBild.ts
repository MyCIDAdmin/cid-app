/**
 * Mitgliedskarte als Bild speichern (Release 2026.11) : zeichnet Vorder- und Rückseite samt QR-Code
 * in ein PNG, das man im Handy ablegen und ohne Netz zeigen kann. Alles passiert im Browser, das
 * Bild verlässt das Gerät nicht. Farben und Verlauf stammen aus `kartendesign.ts` (wie die Anzeige).
 */
import { STILE, verlaufLinie, verlaufStopps } from "../components/adhesions/kartendesign";
import { kartenStilOderStandard } from "../components/adhesions/kartenstile";
import { symbolPfad, vorteilText } from "../components/adhesions/vorteile";
import type { AvantageOffre } from "../types/adhesion";

export interface KartenBildDaten {
  stil: string | null | undefined;
  angebot: string;
  name: string;
  mitgliedsnummer?: string;
  mitgliedSeit?: string;
  gueltigBis?: string;
  kampagne?: string;
  vorteile: AvantageOffre[];
  /** QR als data:-URL (Rückseite). */
  qr?: string;
  /** Beschriftungen in der Sprache der App. */
  texte: {
    titel: string;
    mitgliedSeit: string;
    gueltigBis: string;
    rueckseite: string;
  };
}

/** Breite einer Karte im Bild ; Höhe nach Kartenformat 1,586 : 1. */
const BREITE = 1080;
const HOEHE = Math.round(BREITE / 1.586);
const RAND = 48;
const SCHRIFT = "Inter, system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif";

/** Dateiname aus dem Namen : nur Buchstaben, Ziffern und Bindestriche. */
export function bildDateiname(name: string): string {
  const grundlage = name
    .normalize("NFKD")
    .replace(/[̀-ͯ]/g, "")
    .replace(/[^a-zA-Z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .toLowerCase();
  return `mitgliedskarte${grundlage ? `-${grundlage}` : ""}.png`;
}

function laden(quelle: string): Promise<HTMLImageElement> {
  return new Promise((ok, fehler) => {
    const bild = new Image();
    bild.onload = () => ok(bild);
    bild.onerror = () => fehler(new Error(`Bild nicht ladbar: ${quelle.slice(0, 40)}`));
    bild.src = quelle;
  });
}

function rundesRechteck(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  b: number,
  h: number,
  r: number,
) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + b, y, x + b, y + h, r);
  ctx.arcTo(x + b, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + b, y, r);
  ctx.closePath();
}

function text(
  ctx: CanvasRenderingContext2D,
  inhalt: string,
  x: number,
  y: number,
  opts: {
    groesse: number;
    gewicht?: number;
    farbe: string;
    ausrichtung?: CanvasTextAlign;
    maxBreite?: number;
    mono?: boolean;
  },
) {
  ctx.font = `${opts.gewicht ?? 400} ${opts.groesse}px ${opts.mono ? "ui-monospace, Menlo, Consolas, monospace" : SCHRIFT}`;
  ctx.fillStyle = opts.farbe;
  ctx.textAlign = opts.ausrichtung ?? "left";
  ctx.textBaseline = "alphabetic";
  if (opts.maxBreite) ctx.fillText(inhalt, x, y, opts.maxBreite);
  else ctx.fillText(inhalt, x, y);
}

function kartenflaeche(ctx: CanvasRenderingContext2D, oy: number, stilKey: string, hoehe = HOEHE) {
  const s = STILE[kartenStilOderStandard(stilKey)];
  const l = verlaufLinie(BREITE, hoehe);
  const verlauf = ctx.createLinearGradient(l.x0, oy + l.y0, l.x1, oy + l.y1);
  for (const stopp of verlaufStopps(s.fond)) verlauf.addColorStop(stopp.position, stopp.farbe);
  rundesRechteck(ctx, 0, oy, BREITE, hoehe, 44);
  ctx.fillStyle = verlauf;
  ctx.fill();
  ctx.lineWidth = 3;
  ctx.strokeStyle = s.rahmen;
  ctx.stroke();
  return s;
}

function zeichneVorderseite(
  ctx: CanvasRenderingContext2D,
  oy: number,
  d: KartenBildDaten,
  logo: HTMLImageElement | null,
) {
  const s = kartenflaeche(ctx, oy, String(d.stil ?? ""));
  const links = RAND + 12;
  const rechts = BREITE - RAND - 12;

  // Logo auf weißer Kapsel
  const logoH = 56;
  const logoB = logo ? Math.round((logo.width / logo.height) * logoH) : 0;
  if (logo) {
    rundesRechteck(ctx, links, oy + RAND, logoB + 36, logoH + 20, (logoH + 20) / 2);
    ctx.fillStyle = "rgba(255,255,255,0.92)";
    ctx.fill();
    ctx.drawImage(logo, links + 18, oy + RAND + 10, logoB, logoH);
  }
  text(ctx, d.texte.titel.toUpperCase(), rechts, oy + RAND + 40, {
    groesse: 24,
    gewicht: 600,
    farbe: s.gedaempft,
    ausrichtung: "right",
  });

  // Chip + Angebot + Kampagne
  const mitteY = oy + HOEHE / 2 + 10;
  rundesRechteck(ctx, links, mitteY - 34, 84, 62, 10);
  ctx.strokeStyle = s.text;
  ctx.globalAlpha = 0.6;
  ctx.lineWidth = 3;
  ctx.stroke();
  ctx.globalAlpha = 1;
  text(ctx, d.angebot, links + 112, mitteY + 8, {
    groesse: 60,
    gewicht: 800,
    farbe: s.text,
    maxBreite: rechts - links - 112,
  });
  if (d.kampagne) {
    text(ctx, d.kampagne, links + 112, mitteY + 48, {
      groesse: 26,
      farbe: s.gedaempft,
      maxBreite: rechts - links - 112,
    });
  }

  // Name, Nummer, Daten
  const unten = oy + HOEHE - RAND - 12;
  text(ctx, d.name.toUpperCase(), links, unten - (d.mitgliedsnummer ? 38 : 0), {
    groesse: 38,
    gewicht: 600,
    farbe: s.text,
    maxBreite: (rechts - links) * 0.62,
  });
  if (d.mitgliedsnummer) {
    text(ctx, d.mitgliedsnummer, links, unten, {
      groesse: 28,
      farbe: s.gedaempft,
      mono: true,
    });
  }
  let y = unten - 36;
  if (d.gueltigBis) {
    text(ctx, d.gueltigBis, rechts, unten, {
      groesse: 28,
      gewicht: 600,
      farbe: s.text,
      ausrichtung: "right",
    });
    text(ctx, d.texte.gueltigBis.toUpperCase(), rechts, y, {
      groesse: 20,
      farbe: s.gedaempft,
      ausrichtung: "right",
    });
    y -= 78;
  }
  if (d.mitgliedSeit) {
    text(ctx, d.mitgliedSeit, rechts, y + 42, {
      groesse: 28,
      gewicht: 600,
      farbe: s.text,
      ausrichtung: "right",
    });
    text(ctx, d.texte.mitgliedSeit.toUpperCase(), rechts, y + 6, {
      groesse: 20,
      farbe: s.gedaempft,
      ausrichtung: "right",
    });
  }
}

/** Bricht einen Text an Wortgrenzen um ; ein zu langes Wort wird geteilt. */
export function umbrechen(
  inhalt: string,
  maxBreite: number,
  messen: (t: string) => number,
): string[] {
  const zeilen: string[] = [];
  let zeile = "";
  for (let wort of inhalt.split(/\s+/).filter(Boolean)) {
    if (messen(zeile ? `${zeile} ${wort}` : wort) <= maxBreite) {
      zeile = zeile ? `${zeile} ${wort}` : wort;
      continue;
    }
    if (zeile) zeilen.push(zeile);
    while (wort.length > 1 && messen(wort) > maxBreite) {
      let n = wort.length - 1;
      while (n > 1 && messen(wort.slice(0, n)) > maxBreite) n -= 1;
      zeilen.push(wort.slice(0, n));
      wort = wort.slice(n);
    }
    zeile = wort;
  }
  if (zeile) zeilen.push(zeile);
  return zeilen;
}

const LISTE_OBEN = RAND + 80;
const LISTE_UNTEN = RAND + 60;
const QR_GROESSE = 260;

/** Alle Vorteile ungekürzt : erst kleinere Schrift, reicht das nicht, wird die Rückseite höher. */
function planeListe(ctx: CanvasRenderingContext2D, d: KartenBildDaten, mitQr: boolean) {
  const breite = BREITE - 2 * (RAND + 12) - (mitQr ? QR_GROESSE + 40 : 0);
  const platz = HOEHE - LISTE_OBEN - LISTE_UNTEN;
  for (let groesse = 32; ; groesse -= 2) {
    ctx.font = `400 ${groesse}px ${SCHRIFT}`;
    const einzug = groesse * 1.9;
    const eintraege = d.vorteile.map((v) => ({
      icone: v.icone,
      zeilen: umbrechen(vorteilText(v), breite - einzug, (t) => ctx.measureText(t).width),
    }));
    const zeile = groesse * 1.25;
    const luecke = groesse * 0.45;
    const hoehe = eintraege.reduce((h, e) => h + e.zeilen.length * zeile + luecke, 0);
    if (hoehe <= platz || groesse <= 30)
      return {
        groesse,
        einzug,
        zeile,
        luecke,
        eintraege,
        karte: Math.max(HOEHE, Math.ceil(HOEHE + hoehe - platz)),
      };
  }
}

function zeichneRueckseite(
  ctx: CanvasRenderingContext2D,
  oy: number,
  d: KartenBildDaten,
  qr: HTMLImageElement | null,
  plan: ReturnType<typeof planeListe>,
) {
  const s = kartenflaeche(ctx, oy, String(d.stil ?? ""), plan.karte);
  const links = RAND + 12;
  const rechts = BREITE - RAND - 12;

  text(ctx, d.angebot.toUpperCase(), links, oy + RAND + 36, {
    groesse: 34,
    gewicht: 800,
    farbe: s.text,
    maxBreite: (rechts - links) * 0.6,
  });
  text(ctx, d.texte.rueckseite.toUpperCase(), rechts, oy + RAND + 36, {
    groesse: 22,
    gewicht: 600,
    farbe: s.gedaempft,
    ausrichtung: "right",
  });

  let y = oy + LISTE_OBEN + plan.groesse;
  for (const e of plan.eintraege) {
    ctx.save();
    ctx.translate(links, y - plan.groesse * 0.95);
    ctx.scale(plan.groesse / 19, plan.groesse / 19);
    ctx.strokeStyle = s.text;
    ctx.lineWidth = 1.8;
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    ctx.stroke(new Path2D(symbolPfad(e.icone)));
    ctx.restore();
    for (const zeile of e.zeilen) {
      text(ctx, zeile, links + plan.einzug, y, { groesse: plan.groesse, farbe: s.text });
      y += plan.zeile;
    }
    y += plan.luecke;
  }

  if (qr) {
    const qx = rechts - QR_GROESSE;
    const qy = oy + plan.karte - RAND - 12 - QR_GROESSE;
    rundesRechteck(ctx, qx - 14, qy - 14, QR_GROESSE + 28, QR_GROESSE + 28, 22);
    ctx.fillStyle = "#ffffff";
    ctx.fill();
    ctx.imageSmoothingEnabled = false; // QR-Module scharf halten
    ctx.drawImage(qr, qx, qy, QR_GROESSE, QR_GROESSE);
    ctx.imageSmoothingEnabled = true;
  }
  if (d.mitgliedsnummer) {
    text(ctx, d.mitgliedsnummer, links, oy + plan.karte - RAND - 12, {
      groesse: 28,
      farbe: s.gedaempft,
      mono: true,
    });
  }
}

/** Zeichnet beide Kartenseiten untereinander (weißer Grund) und liefert das PNG. */
export async function erzeugeKartenBild(d: KartenBildDaten): Promise<Blob> {
  if (typeof document !== "undefined" && document.fonts?.ready) await document.fonts.ready;
  const [logo, qr] = await Promise.all([
    laden("/brand/logo-cid-couleur.png").catch(() => null),
    d.qr ? laden(d.qr).catch(() => null) : Promise.resolve(null),
  ]);

  const abstand = 56;
  const canvas = document.createElement("canvas");
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("Canvas nicht verfügbar");
  const plan = planeListe(ctx, d, !!qr);
  canvas.width = BREITE + 2 * abstand;
  canvas.height = HOEHE + plan.karte + 3 * abstand;
  ctx.fillStyle = "#ffffff";
  ctx.fillRect(0, 0, canvas.width, canvas.height);

  ctx.save();
  ctx.translate(abstand, abstand);
  zeichneVorderseite(ctx, 0, d, logo);
  zeichneRueckseite(ctx, HOEHE + abstand, d, qr, plan);
  ctx.restore();

  return new Promise((ok, fehler) =>
    canvas.toBlob(
      (blob) => (blob ? ok(blob) : fehler(new Error("PNG nicht erzeugt"))),
      "image/png",
    ),
  );
}

/**
 * Gibt das Bild ans Gerät : auf dem Handy über das Teilen-Menü (dort gibt es „Bild sichern“), sonst
 * als Download. Liefert „geteilt“ oder „geladen“ ; ein Abbruch im Teilen-Menü ist kein Fehler.
 */
export async function bildSpeichern(blob: Blob, dateiname: string): Promise<"geteilt" | "geladen"> {
  const datei = new File([blob], dateiname, { type: "image/png" });
  const nav = navigator as Navigator & {
    canShare?: (daten: ShareData) => boolean;
  };
  if (typeof nav.share === "function" && nav.canShare?.({ files: [datei] })) {
    try {
      await nav.share({ files: [datei] });
      return "geteilt";
    } catch (e) {
      if (e instanceof DOMException && e.name === "AbortError") return "geteilt";
      // Teilen nicht möglich : Download als Rückfall.
    }
  }
  const adresse = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = adresse;
  link.download = dateiname;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(adresse), 10_000);
  return "geladen";
}

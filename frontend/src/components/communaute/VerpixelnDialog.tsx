/**
 * Gesichter unkenntlich machen (Wunsch Ghazi, 2027-01-01) : Rahmen mit Maus oder Finger ziehen, die
 * Vorschau zeigt gleich das Ergebnis. Gespeichert wird auf dem Server, das Original wird gelöscht.
 */
import { useEffect, useRef, useState, type PointerEvent } from "react";
import { createPortal } from "react-dom";
import { useTranslation } from "react-i18next";

import { useEscapeSchliessen } from "../../hooks/useEscapeSchliessen";
import type { BildBereich } from "../../types/communaute";

const FELDER = 5; // wie im Backend (verpixeln.py)
const MINDESTENS = 0.01;
const HOECHSTENS = 20;
const grenze = (w: number) => Math.min(1, Math.max(0, w));

function rahmen(a: { x: number; y: number }, e: { x: number; y: number }): BildBereich {
  return {
    x: Math.min(a.x, e.x),
    y: Math.min(a.y, e.y),
    b: Math.abs(a.x - e.x),
    h: Math.abs(a.y - e.y),
  };
}

function Vorschau({ bild, bereich }: { bild: HTMLImageElement | null; bereich: BildBereich }) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const flaeche = ref.current;
    if (!flaeche || !bild?.naturalWidth) return;
    const [sx, sy] = [bereich.x * bild.naturalWidth, bereich.y * bild.naturalHeight];
    const [sb, sh] = [bereich.b * bild.naturalWidth, bereich.h * bild.naturalHeight];
    const laenger = Math.max(sb, sh, 1);
    flaeche.width = Math.max(1, Math.round((FELDER * sb) / laenger));
    flaeche.height = Math.max(1, Math.round((FELDER * sh) / laenger));
    flaeche.getContext("2d")?.drawImage(bild, sx, sy, sb, sh, 0, 0, flaeche.width, flaeche.height);
  }, [bild, bereich]);
  return <canvas ref={ref} className="h-full w-full [image-rendering:pixelated]" />;
}

export default function VerpixelnDialog({
  src,
  laeuft,
  fehler,
  onSpeichern,
  onClose,
}: {
  src: string;
  laeuft: boolean;
  fehler: boolean;
  onSpeichern: (bereiche: BildBereich[]) => void;
  onClose: () => void;
}) {
  const { t } = useTranslation("communaute");
  const [bereiche, setBereiche] = useState<BildBereich[]>([]);
  const [start, setStart] = useState<{ x: number; y: number } | null>(null);
  const [entwurf, setEntwurf] = useState<BildBereich | null>(null);
  const [bild, setBild] = useState<HTMLImageElement | null>(null);
  useEscapeSchliessen(onClose);

  function ort(e: PointerEvent<HTMLDivElement>) {
    const r = e.currentTarget.getBoundingClientRect();
    return {
      x: grenze((e.clientX - r.left) / (r.width || 1)),
      y: grenze((e.clientY - r.top) / (r.height || 1)),
    };
  }
  function fertig() {
    if (entwurf && entwurf.b >= MINDESTENS && entwurf.h >= MINDESTENS)
      setBereiche((alt) => [...alt, entwurf]);
    setStart(null);
    setEntwurf(null);
  }

  const alle = entwurf ? [...bereiche, entwurf] : bereiche;
  return createPortal(
    <div
      role="dialog"
      aria-modal="true"
      aria-label={t("verpixeln.titel")}
      data-verpixeln
      className="fixed inset-0 z-[60] flex overflow-y-auto bg-black p-4"
    >
      <div className="m-auto flex max-w-full flex-col items-center gap-3">
        <p className="max-w-lg text-center text-sm text-white">{t("verpixeln.anleitung")}</p>
        <div
          data-testid="verpixeln-flaeche"
          className="relative inline-block cursor-crosshair touch-none select-none overflow-hidden"
          onPointerDown={(e) => {
            if (laeuft || bereiche.length >= HOECHSTENS) return;
            e.currentTarget.setPointerCapture?.(e.pointerId);
            setStart(ort(e));
          }}
          onPointerMove={(e) => start && setEntwurf(rahmen(start, ort(e)))}
          onPointerUp={fertig}
          onPointerCancel={() => {
            setStart(null);
            setEntwurf(null);
          }}
        >
          <img
            src={src}
            alt=""
            draggable={false}
            onLoad={(e) => setBild(e.currentTarget)}
            className="block max-h-[60vh] max-w-full"
          />
          {alle.map((b, i) => (
            <div
              key={i}
              data-testid="verpixelt"
              className="pointer-events-none absolute outline outline-2 outline-white"
              style={{
                left: `${b.x * 100}%`,
                top: `${b.y * 100}%`,
                width: `${b.b * 100}%`,
                height: `${b.h * 100}%`,
              }}
            >
              <Vorschau bild={bild} bereich={b} />
            </div>
          ))}
        </div>
        <p className="max-w-lg text-center text-xs text-white/80">{t("verpixeln.endgueltig")}</p>
        {fehler && (
          <p role="alert" className="text-sm font-semibold text-red-300">
            {t("foto_gespraech.fehler")}
          </p>
        )}
        <div className="flex flex-wrap justify-center gap-2 text-sm">
          <button
            type="button"
            disabled={bereiche.length === 0 || laeuft}
            onClick={() => onSpeichern(bereiche)}
            className="rounded-cid bg-ca px-4 py-2 font-semibold text-white hover:bg-cad disabled:opacity-50"
          >
            {t(laeuft ? "verpixeln.laeuft" : "verpixeln.speichern", { count: bereiche.length })}
          </button>
          <button
            type="button"
            disabled={bereiche.length === 0 || laeuft}
            onClick={() => setBereiche((alt) => alt.slice(0, -1))}
            className="rounded-cid border border-white/50 px-4 py-2 text-white disabled:opacity-50"
          >
            {t("verpixeln.zurueck")}
          </button>
          <button
            type="button"
            disabled={laeuft}
            onClick={onClose}
            className="rounded-cid border border-white/50 px-4 py-2 text-white disabled:opacity-50"
          >
            {t("foto_gespraech.nein")}
          </button>
        </div>
      </div>
    </div>,
    document.body,
  );
}

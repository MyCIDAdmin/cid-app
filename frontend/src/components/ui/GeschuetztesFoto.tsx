/**
 * Foto in groß, mit Schutz gegen Weitergabe : über dem Bild steht blass, wer es gerade ansieht. Ein
 * Bildschirmfoto lässt sich im Browser nicht verhindern, es zeigt so aber, von wem es stammt. Verliert
 * das Fenster den Fokus, wird das Bild unscharf ; beim Drucken fehlt es (index.css).
 */
import { useEffect, useState } from "react";

import { useAuthStore } from "../../store/authStore";
import { lokaleSprache } from "../../utils/datum";

function useImVordergrund(): boolean {
  const [vorne, setVorne] = useState(true);
  useEffect(() => {
    const an = () => setVorne(true);
    const aus = () => setVorne(false);
    const wechsel = () => setVorne(!document.hidden);
    window.addEventListener("focus", an);
    window.addEventListener("blur", aus);
    document.addEventListener("visibilitychange", wechsel);
    return () => {
      window.removeEventListener("focus", an);
      window.removeEventListener("blur", aus);
      document.removeEventListener("visibilitychange", wechsel);
    };
  }, []);
  return vorne;
}

export default function GeschuetztesFoto({
  src,
  alt,
  className = "",
}: {
  src: string;
  alt: string;
  className?: string;
}) {
  const user = useAuthStore((s) => s.user);
  const vorne = useImVordergrund();
  const name = user && ([user.prenom, user.nom].filter(Boolean).join(" ") || user.email);
  const zeile = ["MyCID", name, new Date().toLocaleDateString(lokaleSprache())]
    .filter(Boolean)
    .join(" · ");
  return (
    <div data-geschuetzt className="nicht-drucken relative overflow-hidden rounded-cid">
      <img
        src={src}
        alt={alt}
        className={`${className} transition-[filter] ${vorne ? "" : "blur-2xl"}`}
      />
      <div
        aria-hidden="true"
        data-testid="foto-kennung"
        className="absolute inset-0 flex select-none flex-col items-center justify-around overflow-hidden text-sm font-semibold text-white/25 [text-shadow:0_0_2px_rgba(0,0,0,0.35)]"
      >
        {[0, 1, 2, 3].map((i) => (
          <span key={i} className="-rotate-[20deg] whitespace-nowrap">
            {zeile}
            <span className="ml-16">{zeile}</span>
          </span>
        ))}
      </div>
    </div>
  );
}

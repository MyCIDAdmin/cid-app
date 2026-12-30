/** Was eine Korrektur zurücknimmt, und was schon genutzt ist und deshalb bleibt. */
import { useTranslation } from "react-i18next";

import type { KorrekturFolge } from "../../types/zahlungskorrektur";

export default function FolgenListe({
  folgen,
  erledigt = false,
}: {
  folgen: KorrekturFolge[];
  erledigt?: boolean;
}) {
  const { t } = useTranslation("cotisations");
  const gruppen = [
    ["zurueck", folgen.filter((f) => f.zurueck)],
    ["bleibt", folgen.filter((f) => !f.zurueck)],
  ] as const;
  return (
    <>
      {gruppen
        .filter(([, liste]) => liste.length > 0)
        .map(([gruppe, liste]) => (
          <div
            key={gruppe}
            className={`mt-3 rounded-cid p-3 text-sm ${gruppe === "zurueck" ? "bg-status-warningBg text-status-warningText" : "bg-bg-tertiary/50 text-text-secondary"}`}
          >
            <p className="font-semibold">
              {t(
                `korrektur.folgen_${gruppe}${erledigt && gruppe === "zurueck" ? "_erledigt" : ""}`,
              )}
            </p>
            <ul className="mt-1 list-disc space-y-0.5 pl-5">
              {liste.map((f) => (
                <li key={`${f.art}-${f.name}`}>
                  {t(`korrektur.folge.${f.art}`, { name: f.name })}
                </li>
              ))}
            </ul>
          </div>
        ))}
    </>
  );
}

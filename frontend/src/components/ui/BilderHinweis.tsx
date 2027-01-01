import { useTranslation } from "react-i18next";

import FotoEntfernenKnopf from "./FotoEntfernenKnopf";

/** Herunterladen und Weiterverwenden sind untersagt ; Abgebildete können die Löschung beauftragen. */
export default function BilderHinweis({
  className = "",
  pfad,
}: {
  className?: string;
  pfad?: string;
}) {
  const { t } = useTranslation("common");
  return (
    <p className={`text-[11px] text-text-tertiary ${className}`}>
      {t("bilder_hinweis")} {t("foto_entfernen.frage")} <FotoEntfernenKnopf pfad={pfad} />
    </p>
  );
}

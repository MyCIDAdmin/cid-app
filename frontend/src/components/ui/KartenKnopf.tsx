import { useTranslation } from "react-i18next";

import { erlaubeFremdinhalt, useFremdinhalt } from "../../hooks/useFremdinhalt";

/**
 * Klappt die Karte auf. Der Klick ist zugleich die Zustimmung, sie von Google zu laden ; der Hinweis
 * darauf steht deshalb schon vorher daneben.
 */
export default function KartenKnopf({
  offen,
  zeigen,
  verbergen,
  onWechsel,
}: {
  offen: boolean;
  zeigen: string;
  verbergen: string;
  onWechsel: () => void;
}) {
  const { t } = useTranslation("common");
  const erlaubt = useFremdinhalt("google");
  return (
    <div className="flex flex-wrap items-baseline gap-x-2 text-xs">
      <button
        type="button"
        onClick={() => {
          if (!offen) erlaubeFremdinhalt("google");
          onWechsel();
        }}
        className="font-medium text-ca hover:underline"
      >
        {offen ? verbergen : zeigen}
      </button>
      {!erlaubt && <span className="text-text-tertiary">{t("fremdinhalt.google.kurz")}</span>}
    </div>
  );
}

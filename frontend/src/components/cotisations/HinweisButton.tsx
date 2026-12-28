/** Knopf „Hinweis senden“ für eine einzelne offene Zahlung (öffnet den Dialog). */
import { useState } from "react";
import { useTranslation } from "react-i18next";

import type { HinweisQuelle } from "../../types/zahlungshinweis";
import ZahlungshinweisDialog from "./ZahlungshinweisDialog";

interface Props {
  quelle: HinweisQuelle;
  id: string;
  bezeichnung: string;
}

export default function HinweisButton({ quelle, id, bezeichnung }: Props) {
  const { t } = useTranslation("cotisations");
  const [offen, setOffen] = useState(false);
  return (
    <>
      <button
        type="button"
        onClick={() => setOffen(true)}
        className="whitespace-nowrap rounded-cid border border-ca px-2 py-1 text-xs font-medium text-ca hover:bg-cal"
      >
        {t("zahlungshinweis.knopf")}
      </button>
      {offen && (
        <ZahlungshinweisDialog
          quelle={quelle}
          objekte={[id]}
          bezeichnung={bezeichnung}
          onClose={() => setOffen(false)}
        />
      )}
    </>
  );
}

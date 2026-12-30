/** Zahlungskorrekturen genehmigen (Vier-Augen-Prinzip) und die entschiedenen ansehen. */
import { useTranslation } from "react-i18next";

import KorrekturKarte from "../../components/cotisations/KorrekturKarte";
import { useKorrekturen } from "../../hooks/useZahlungskorrekturen";

export default function ZahlungskorrekturenPage() {
  const { t } = useTranslation("cotisations");
  const offene = useKorrekturen({ status: "offen" });
  const alle = useKorrekturen({});
  const entschieden = (alle.data ?? []).filter((k) => k.status !== "offen");

  return (
    <div className="max-w-3xl">
      <h1 className="text-xl font-bold text-text-primary">{t("korrektur.seite_titel")}</h1>
      <p className="mb-4 text-sm text-text-tertiary">{t("korrektur.seite_text")}</p>
      {(offene.isError || alle.isError) && (
        <p role="alert" className="text-sm text-status-dangerText">
          {t("korrektur.fehler_laden")}
        </p>
      )}
      <h2 className="mb-2 text-sm font-bold text-text-primary">{t("korrektur.offene")}</h2>
      {offene.data?.length === 0 && (
        <p className="text-sm text-text-tertiary">{t("korrektur.keine_offen")}</p>
      )}
      <div className="space-y-3">
        {offene.data?.map((k) => (
          <KorrekturKarte key={k.id} korrektur={k} />
        ))}
      </div>
      {entschieden.length > 0 && (
        <>
          <h2 className="mb-2 mt-6 text-sm font-bold text-text-primary">
            {t("korrektur.entschiedene")}
          </h2>
          <div className="space-y-3">
            {entschieden.map((k) => (
              <KorrekturKarte key={k.id} korrektur={k} />
            ))}
          </div>
        </>
      )}
    </div>
  );
}

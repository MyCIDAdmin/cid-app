/** Neuen Wiederherstellungscode zeigen und erst weitermachen, wenn er nachweislich notiert ist. */
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { codeNormal } from "../../utils/tresorKrypto";
import { FELD, Fehler, HAUPT, Kopieren, LABEL } from "./ui";

interface Props {
  code: string;
  ortVorgabe?: string;
  laeuft: boolean;
  fehler: string | null;
  knopf: string;
  onFertig: (codeOrt: string) => void;
}

export default function CodeSichern({
  code,
  ortVorgabe = "",
  laeuft,
  fehler,
  knopf,
  onFertig,
}: Props) {
  const { t } = useTranslation("tresor");
  const [ort, setOrt] = useState(ortVorgabe);
  const [probe, setProbe] = useState("");
  const [falsch, setFalsch] = useState(false);
  const teile = [code.slice(0, 19), code.slice(20)];
  return (
    <form
      className="space-y-4"
      onSubmit={(e) => {
        e.preventDefault();
        const stimmt = codeNormal(probe) === code.slice(-4);
        setFalsch(!stimmt);
        if (stimmt) onFertig(ort.trim());
      }}
    >
      <p className="text-sm text-text-secondary">{t("code.erklaerung")}</p>
      <div className="grid gap-3 sm:grid-cols-2">
        {teile.map((teil, i) => (
          <div key={i} className="min-w-0 rounded-cid bg-bg-tertiary p-3">
            <p className="text-xs text-text-secondary">{t("code.teil", { nr: i + 1 })}</p>
            <p className="my-2 break-words font-mono text-base font-semibold text-text-primary">
              {teil}
            </p>
            <Kopieren wert={teil} label={t("kopieren")} />
          </div>
        ))}
      </div>
      <Kopieren wert={code} label={t("code.ganz")} />
      <p className="text-sm text-text-secondary">{t("code.zwei_orte")}</p>
      <label className={LABEL}>
        {t("code.ort")}
        <input
          required
          maxLength={200}
          value={ort}
          placeholder={t("code.ort_beispiel")}
          onChange={(e) => setOrt(e.target.value)}
          className={FELD}
        />
      </label>
      <label className={LABEL}>
        {t("code.probe")}
        <input
          required
          value={probe}
          autoComplete="off"
          onChange={(e) => setProbe(e.target.value)}
          className={`${FELD} font-mono`}
        />
      </label>
      <Fehler text={falsch ? t("code.probe_falsch") : fehler} />
      <button type="submit" disabled={laeuft} className={HAUPT}>
        {laeuft ? t("laeuft") : knopf}
      </button>
    </form>
  );
}

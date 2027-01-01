/** Eigenes Tresor-Passwort festlegen (zweimal eingeben, nur starke Passwörter). */
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { istSchwach } from "../../utils/tresorPasswort";
import { Fehler, GeheimFeld, HAUPT, LABEL } from "./ui";

interface Props {
  knopf: string;
  laeuft?: boolean;
  fehler?: string | null;
  mitAltem?: boolean;
  onFertig: (passwort: string, alt: string) => void;
}

export default function PasswortWaehlen({ knopf, laeuft, fehler, mitAltem, onFertig }: Props) {
  const { t } = useTranslation("tresor");
  const [alt, setAlt] = useState("");
  const [eins, setEins] = useState("");
  const [zwei, setZwei] = useState("");
  const [hinweis, setHinweis] = useState<string | null>(null);
  const feld = (label: string, wert: string, setzen: (v: string) => void) => (
    <label className={LABEL}>
      {label}
      <GeheimFeld required value={wert} onChange={(e) => setzen(e.target.value)} />
    </label>
  );
  return (
    <form
      className="max-w-md space-y-3"
      onSubmit={(e) => {
        e.preventDefault();
        const neu = istSchwach(eins, 14)
          ? t("passwort.schwach")
          : eins !== zwei
            ? t("passwort.ungleich")
            : null;
        setHinweis(neu);
        if (!neu) onFertig(eins, alt);
      }}
    >
      {mitAltem && feld(t("passwort.alt"), alt, setAlt)}
      {feld(t("passwort.neu"), eins, setEins)}
      {feld(t("passwort.wiederholen"), zwei, setZwei)}
      <p className="text-xs text-text-tertiary">{t("passwort.regel")}</p>
      <Fehler text={hinweis ?? fehler ?? null} />
      <button type="submit" disabled={laeuft} className={HAUPT}>
        {laeuft ? t("laeuft") : knopf}
      </button>
    </form>
  );
}

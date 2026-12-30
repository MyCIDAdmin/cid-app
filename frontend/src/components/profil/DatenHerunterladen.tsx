/** Eigene Daten herunterladen (Art. 15 und 20 DSGVO), nach Eingabe des Passworts. */
import { useMutation } from "@tanstack/react-query";
import { isAxiosError } from "axios";
import { type FormEvent, useState } from "react";
import { useTranslation } from "react-i18next";

import { ladeMeineDaten } from "../../api/datenschutz";
import { declencherTelechargement } from "../../utils/telechargement";

export default function DatenHerunterladen() {
  const { t } = useTranslation("datenschutz");
  const [offen, setOffen] = useState(false);
  const [passwort, setPasswort] = useState("");
  const laden = useMutation({
    mutationFn: ladeMeineDaten,
    onSuccess: (blob) => {
      declencherTelechargement(blob, "MyCID-Daten.zip");
      setOffen(false);
      setPasswort("");
    },
  });
  const falsch = isAxiosError(laden.error) && laden.error.response?.status === 400;

  function absenden(e: FormEvent) {
    e.preventDefault();
    if (passwort) laden.mutate(passwort);
  }

  return (
    <div className="mb-4">
      <p className="mb-2 text-xs text-text-tertiary">{t("mein.laden_hinweis")}</p>
      {!offen && (
        <button
          type="button"
          onClick={() => setOffen(true)}
          className="rounded-cid border border-ca px-3 py-1.5 text-sm font-medium text-ca"
        >
          {t("mein.laden")}
        </button>
      )}
      {offen && (
        <form onSubmit={absenden} className="flex flex-wrap items-end gap-2">
          <label className="text-xs text-text-secondary">
            {t("mein.passwort")}
            <input
              type="password"
              autoComplete="current-password"
              value={passwort}
              onChange={(e) => setPasswort(e.target.value)}
              className="mt-1 block w-56 rounded-cid border border-text-tertiary/30 bg-bg-primary px-3 py-1.5 text-sm text-text-primary"
            />
          </label>
          <button
            type="submit"
            disabled={!passwort || laden.isPending}
            className="rounded-cid bg-ca px-3 py-1.5 text-sm font-medium text-white disabled:opacity-50"
          >
            {t(laden.isPending ? "mein.laden_laeuft" : "mein.laden")}
          </button>
        </form>
      )}
      {laden.isError && (
        <p role="alert" className="mt-2 text-xs text-status-dangerText">
          {t(falsch ? "mein.passwort_falsch" : "fehler")}
        </p>
      )}
    </div>
  );
}

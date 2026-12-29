/**
 * Eine Person prüfen und anonymisieren : was vorher zu klären ist, was entfernt wird und was ohne
 * Namen bleibt. Unumkehrbar, deshalb muss das Wort eingetippt werden.
 */
import { useState } from "react";
import { useTranslation } from "react-i18next";

import type { Loeschvorgang, Person } from "../../api/datenschutz";
import { useAnonymisieren, useVorschau } from "../../hooks/useDatenschutz";
import { extractApiErrorMessage } from "../../utils/apiError";
import { lokaleSprache } from "../../utils/datum";

const WORT = "ANONYMISIEREN";
const FELD =
  "mt-1 block w-full max-w-sm rounded-cid border border-text-tertiary/30 bg-bg-primary px-3 py-2 text-sm";
const ENTFERNT = ["stammdaten", "konto", "nachrichten", "familie", "geraete"] as const;
const BLEIBT = ["zahlungen", "mitgliedschaft", "beitraege", "statistik"] as const;

export default function PersonAnonymisieren({
  person,
  onFertig,
  onAbbrechen,
}: {
  person: Person;
  onFertig: (vorgang: Loeschvorgang) => void;
  onAbbrechen: () => void;
}) {
  const { t } = useTranslation("datenschutz");
  const vorschau = useVorschau(person);
  const anonymisieren = useAnonymisieren();
  const [grund, setGrund] = useState("");
  const [wort, setWort] = useState("");
  const v = vorschau.data;
  const gesperrt = !v || v.hindernisse.length > 0;

  return (
    <section
      aria-labelledby="person-titel"
      className="mb-4 rounded-cid-lg border border-status-dangerText/40 bg-bg-primary p-4 shadow-sm"
    >
      <h2 id="person-titel" className="text-sm font-bold text-text-primary">
        {t("person.titel", { name: person.name })}
      </h2>
      <p className="text-xs text-text-tertiary">
        {[person.nummer, person.email].filter(Boolean).join(" · ")}
      </p>
      {vorschau.isLoading && <p className="mt-3 text-sm text-text-tertiary">{t("laden")}</p>}
      {vorschau.isError && <p className="mt-3 text-sm text-status-dangerText">{t("fehler")}</p>}
      {v && v.hindernisse.length > 0 && (
        <div className="mt-3 rounded-cid bg-status-dangerBg p-3 text-sm text-status-dangerText">
          <p className="font-medium">{t("person.zuerst_klaeren")}</p>
          <ul className="ml-4 list-disc">
            {v.hindernisse.map((h) => (
              <li key={h}>{t(`hindernis.${h}`)}</li>
            ))}
          </ul>
        </div>
      )}
      {v && v.hinweise.length > 0 && (
        <div className="mt-3 rounded-cid bg-status-warningBg p-3 text-sm text-status-warningText">
          <p className="font-medium">{t("person.beachten")}</p>
          <ul className="ml-4 list-disc">
            {v.hinweise.map((h) => (
              <li key={h.code}>{t(`hinweis.${h.code}`, { n: h.anzahl })}</li>
            ))}
          </ul>
        </div>
      )}
      {v && !gesperrt && (
        <>
          <div className="mt-3 grid gap-3 text-sm text-text-secondary sm:grid-cols-2">
            <div>
              <h3 className="font-medium text-text-primary">{t("person.wird_entfernt")}</h3>
              <ul className="ml-4 list-disc">
                {ENTFERNT.map((k) => (
                  <li key={k}>{t(`entfernt.${k}`)}</li>
                ))}
              </ul>
            </div>
            <div>
              <h3 className="font-medium text-text-primary">{t("person.bleibt")}</h3>
              <ul className="ml-4 list-disc">
                {BLEIBT.map((k) => (
                  <li key={k}>{t(`bleibt.${k}`)}</li>
                ))}
              </ul>
            </div>
          </div>
          <p className="mt-3 text-sm text-text-secondary">
            {v.aufbewahren_bis
              ? t("person.archiv", {
                  datum: new Date(v.aufbewahren_bis).toLocaleDateString(lokaleSprache()),
                })
              : t("person.kein_archiv")}
          </p>
          <label className="mt-3 block text-sm text-text-secondary">
            {t("person.grund")}
            <input
              value={grund}
              maxLength={300}
              onChange={(e) => setGrund(e.target.value)}
              className={FELD}
            />
          </label>
          <label className="mt-3 block text-sm text-text-secondary">
            {t("person.wort", { wort: WORT })}
            <input
              value={wort}
              autoComplete="off"
              onChange={(e) => setWort(e.target.value)}
              className={FELD}
            />
          </label>
        </>
      )}
      {anonymisieren.isError && (
        <p role="alert" className="mt-2 text-sm text-status-dangerText">
          {extractApiErrorMessage(anonymisieren.error, t("fehler"))}
        </p>
      )}
      <div className="mt-4 flex flex-wrap gap-2">
        {!gesperrt && (
          <button
            type="button"
            disabled={wort.trim() !== WORT || anonymisieren.isPending}
            onClick={() =>
              anonymisieren.mutate({ person, grund, bestaetigung: WORT }, { onSuccess: onFertig })
            }
            className="rounded-cid bg-status-dangerText px-3 py-1.5 text-sm font-medium text-white disabled:opacity-50"
          >
            {t(anonymisieren.isPending ? "laden" : "person.ausfuehren")}
          </button>
        )}
        <button
          type="button"
          onClick={onAbbrechen}
          className="rounded-cid border border-text-tertiary/30 px-3 py-1.5 text-sm text-text-secondary"
        >
          {t("abbrechen")}
        </button>
      </div>
    </section>
  );
}

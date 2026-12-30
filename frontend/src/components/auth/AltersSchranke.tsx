/**
 * Zugang nur für Erwachsene (30.12.2026). Fehlt das Geburtsdatum, fragt diese Seite einmal danach ;
 * unter 18 erklärt sie, ab wann der Zugang offen ist. Der Server sperrt unabhängig davon jede
 * Anfrage (apps.accounts.alter) ; diese Seite ist nur die verständliche Anzeige dazu.
 */
import { type FormEvent, type PropsWithChildren, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { Link, useLocation } from "react-router-dom";

import { gebeGeburtsdatumAn, getAlterStand } from "../../api/alter";
import { fetchMe } from "../../api/auth";
import { queryClient } from "../../queryClient";
import { useAuthStore } from "../../store/authStore";
import { alterInJahren, MINDESTALTER } from "../../utils/alter";
import { extractApiErrorMessage } from "../../utils/apiError";
import { heuteIso, lokaleSprache } from "../../utils/datum";
import BrandLogo from "../ui/BrandLogo";

const FREI = [
  "/login",
  "/register",
  "/fan",
  "/forgot-password",
  "/reset-password",
  "/impressum",
  "/datenschutz",
  "/nutzungsbedingungen",
  "/erstattungsrichtlinie",
];
const KONTAKT = "info@clubistesindeutschland.org";

export default function AltersSchranke({ children }: PropsWithChildren) {
  const user = useAuthStore((s) => s.user);
  const { pathname } = useLocation();
  const stand = user?.alter_status ?? "ok";
  if (stand === "ok" || FREI.includes(pathname)) return <>{children}</>;
  return stand === "fehlt" ? <GeburtsdatumFragen /> : <Unter18 />;
}

function Rahmen({ titel, children }: PropsWithChildren<{ titel: string }>) {
  const { t } = useTranslation("auth");
  const logout = useAuthStore((s) => s.logout);
  return (
    <main className="flex min-h-screen items-center justify-center bg-gradient-to-br from-sb to-ca p-4">
      <div className="w-full max-w-[460px] rounded-cid-lg bg-bg-primary p-8 shadow-2xl">
        <BrandLogo className="mx-auto h-[54px] w-[54px] shadow-lg shadow-ca/50" />
        <h1 className="mt-3 text-center text-lg font-bold text-text-primary">{titel}</h1>
        {children}
        <div className="mt-6 flex flex-wrap justify-center gap-x-4 gap-y-1 text-xs">
          <button type="button" onClick={logout} className="font-medium text-ca underline">
            {t("alter.abmelden")}
          </button>
          <Link to="/datenschutz" className="text-text-secondary underline">
            {t("alter.datenschutz")}
          </Link>
        </div>
      </div>
    </main>
  );
}

function GeburtsdatumFragen() {
  const { t } = useTranslation("auth");
  const setUser = useAuthStore((s) => s.setUser);
  const [datum, setDatum] = useState("");
  const [richtig, setRichtig] = useState(false);
  const senden = useMutation({
    mutationFn: () => gebeGeburtsdatumAn(datum),
    onSuccess: async () => {
      setUser(await fetchMe());
      await queryClient.invalidateQueries();
    },
  });
  const alter = alterInJahren(datum);

  function abschicken(e: FormEvent) {
    e.preventDefault();
    if (alter !== null && richtig) senden.mutate();
  }

  return (
    <Rahmen titel={t("alter.frage_titel")}>
      <p className="mt-2 text-center text-sm text-text-secondary">{t("alter.frage_text")}</p>
      <form onSubmit={abschicken} className="mt-4 flex flex-col gap-3">
        <div>
          <label
            htmlFor="alter-datum"
            className="mb-1 block text-xs font-medium text-text-secondary"
          >
            {t("register.date_naissance")}
          </label>
          <input
            id="alter-datum"
            type="date"
            autoComplete="bday"
            max={heuteIso()}
            value={datum}
            onChange={(e) => {
              setDatum(e.target.value);
              setRichtig(false);
            }}
            className="w-full rounded-cid border border-text-tertiary/30 bg-bg-primary px-3 py-2 text-sm"
          />
        </div>
        {alter !== null && (
          <>
            {alter < MINDESTALTER && (
              <p className="rounded-cid bg-status-warningBg p-3 text-sm text-status-warningText">
                {t("alter.frage_unter_18", { count: alter })}
              </p>
            )}
            <label className="flex items-start gap-2 text-sm text-text-primary">
              <input
                type="checkbox"
                className="mt-1 accent-ca"
                checked={richtig}
                onChange={(e) => setRichtig(e.target.checked)}
              />
              {t("alter.frage_richtig", { count: alter })}
            </label>
          </>
        )}
        {senden.isError && (
          <p role="alert" className="text-sm text-status-dangerText">
            {extractApiErrorMessage(senden.error, t("register.error_generique"))}
          </p>
        )}
        <button
          type="submit"
          disabled={alter === null || !richtig || senden.isPending}
          className="rounded-cid bg-ca py-2.5 text-sm font-semibold text-white hover:bg-cad disabled:opacity-50"
        >
          {t("alter.frage_senden")}
        </button>
      </form>
    </Rahmen>
  );
}

function Unter18() {
  const { t } = useTranslation("auth");
  const setUser = useAuthStore((s) => s.setUser);
  // Beim Öffnen neu prüfen : am 18. Geburtstag oder nach einer Berichtigung geht es direkt weiter.
  const stand = useQuery({
    queryKey: ["alter-stand"],
    queryFn: async () => {
      const antwort = await getAlterStand();
      if (antwort.status !== "unter_18") setUser(await fetchMe());
      return antwort;
    },
    staleTime: 0,
  });
  return (
    <Rahmen titel={t("alter.gesperrt_titel")}>
      <div className="mt-3 space-y-3 text-sm text-text-secondary">
        <p>
          {stand.data?.frei_ab
            ? t("alter.gesperrt_ab", {
                datum: new Date(stand.data.frei_ab).toLocaleDateString(lokaleSprache()),
              })
            : t("alter.gesperrt")}
        </p>
        <p>{t("alter.gesperrt_daten")}</p>
        <p>{t("alter.gesperrt_eltern")}</p>
        <p>
          {t("alter.gesperrt_falsch")}{" "}
          <a href={`mailto:${KONTAKT}`} className="break-all font-medium text-ca underline">
            {KONTAKT}
          </a>
        </p>
      </div>
    </Rahmen>
  );
}

/**
 * Zahlungsverbindungen (Wunsch Ghazi, 2026-12-28) : Bankkonto und PayPal des Vereins in der App
 * pflegen. Finanzdirektor liest, nur der App-Administrator ändert (Backend :
 * ZahlungsverbindungPermission). Das PayPal-Secret wird nie wieder angezeigt.
 */
import { type FormEvent, type ReactNode, useState } from "react";
import { useTranslation } from "react-i18next";

import QrBildFeld from "../../components/cotisations/QrBildFeld";
import {
  useAendereZahlungsverbindung,
  useTestePayPal,
  useZahlungsverbindung,
} from "../../hooks/useZahlungshinweise";
import { hasRoleAtLeast, ROLE_LEVELS, useAuthStore } from "../../store/authStore";
import type { Zahlungsverbindung, ZahlungsverbindungPatch } from "../../types/zahlungshinweis";
import { extractApiErrorMessage } from "../../utils/apiError";

const FELDER = [
  "kontoinhaber",
  "iban",
  "bic",
  "bank",
  "paypal_email",
  "paypal_hinweis_de",
  "paypal_hinweis_fr",
  "paypal_modus",
  "paypal_client_id",
  "paypal_webhook_id",
] as const;
type Feld = (typeof FELDER)[number];

const FELD_KLASSE =
  "w-full rounded-cid border border-text-tertiary/30 bg-bg-primary px-2 py-1.5 text-sm disabled:opacity-60";

function Karte({ titel, text, children }: { titel: string; text: string; children: ReactNode }) {
  return (
    <section className="mb-4 rounded-cid-lg bg-bg-primary p-4 shadow-sm">
      <h2 className="text-sm font-bold text-text-primary">{titel}</h2>
      <p className="mb-3 text-xs text-text-tertiary">{text}</p>
      <div className="grid gap-3 md:grid-cols-2">{children}</div>
    </section>
  );
}

function Formular({ daten, darfAendern }: { daten: Zahlungsverbindung; darfAendern: boolean }) {
  const { t } = useTranslation("cotisations");
  const aendern = useAendereZahlungsverbindung();
  const test = useTestePayPal();
  const start = Object.fromEntries(FELDER.map((f) => [f, daten[f]])) as Record<Feld, string>;
  const [werte, setWerte] = useState(start);
  const [secret, setSecret] = useState("");

  const patch = Object.fromEntries(
    FELDER.filter((f) => werte[f].trim() !== daten[f]).map((f) => [f, werte[f].trim()]),
  ) as ZahlungsverbindungPatch;
  if (secret.trim()) patch.paypal_client_secret = secret.trim();
  const geaendert = Object.keys(patch).length > 0;

  function uebernehmen(p: ZahlungsverbindungPatch) {
    aendern.mutate(p, {
      onSuccess: (neu) => {
        setWerte(Object.fromEntries(FELDER.map((f) => [f, neu[f]])) as Record<Feld, string>);
        setSecret("");
        test.reset();
      },
    });
  }

  function speichern(e: FormEvent) {
    e.preventDefault();
    if (!geaendert) return;
    const fragen = [
      "iban" in patch && t("zahlungsverbindung.iban_bestaetigen"),
      (("iban" in patch && daten.qr_bank_url) ||
        ("paypal_email" in patch && daten.qr_paypal_url)) &&
        t("zahlungsverbindung.qr.wird_entfernt"),
    ].filter(Boolean);
    if (fragen.length > 0 && !window.confirm(fragen.join("\n\n"))) return;
    uebernehmen(patch);
  }

  const feld = (f: Feld, typ = "text") => (
    <div>
      <label htmlFor={`zv-${f}`} className="mb-1 block text-xs font-semibold text-text-secondary">
        {t(`zahlungsverbindung.feld.${f}`)}
      </label>
      <input
        id={`zv-${f}`}
        type={typ}
        value={werte[f]}
        disabled={!darfAendern}
        autoComplete="off"
        onChange={(e) => setWerte((w) => ({ ...w, [f]: e.target.value }))}
        className={FELD_KLASSE}
      />
    </div>
  );

  return (
    <form onSubmit={speichern}>
      <Karte titel={t("zahlungsverbindung.bank_titel")} text={t("zahlungsverbindung.bank_text")}>
        {feld("kontoinhaber")}
        {feld("iban")}
        {feld("bic")}
        {feld("bank")}
        <QrBildFeld art="bank" url={daten.qr_bank_url} darfAendern={darfAendern} />
      </Karte>

      <Karte
        titel={t("zahlungsverbindung.paypal_titel")}
        text={t("zahlungsverbindung.paypal_text")}
      >
        {feld("paypal_email", "email")}
        <div className="hidden md:block" />
        {feld("paypal_hinweis_de")}
        {feld("paypal_hinweis_fr")}
        <QrBildFeld art="paypal" url={daten.qr_paypal_url} darfAendern={darfAendern} />
      </Karte>

      <Karte titel={t("zahlungsverbindung.api_titel")} text={t("zahlungsverbindung.api_text")}>
        <p className="text-sm text-text-primary md:col-span-2">
          {t(`zahlungsverbindung.quelle.${daten.paypal_quelle}`)}
        </p>
        <div>
          <label
            htmlFor="zv-paypal_modus"
            className="mb-1 block text-xs font-semibold text-text-secondary"
          >
            {t("zahlungsverbindung.feld.paypal_modus")}
          </label>
          <select
            id="zv-paypal_modus"
            value={werte.paypal_modus}
            disabled={!darfAendern}
            onChange={(e) => setWerte((w) => ({ ...w, paypal_modus: e.target.value }))}
            className={FELD_KLASSE}
          >
            <option value="sandbox">{t("zahlungsverbindung.modus.sandbox")}</option>
            <option value="live">{t("zahlungsverbindung.modus.live")}</option>
          </select>
        </div>
        {feld("paypal_client_id")}
        <div>
          <label
            htmlFor="zv-secret"
            className="mb-1 block text-xs font-semibold text-text-secondary"
          >
            {t("zahlungsverbindung.feld.secret")}
          </label>
          <input
            id="zv-secret"
            type="password"
            autoComplete="new-password"
            value={secret}
            disabled={!darfAendern}
            onChange={(e) => setSecret(e.target.value)}
            placeholder={
              t(
                daten.paypal_secret_gesetzt
                  ? "zahlungsverbindung.secret_gesetzt"
                  : "zahlungsverbindung.secret_fehlt",
              ) ?? ""
            }
            className={FELD_KLASSE}
          />
          {daten.paypal_secret_gesetzt && darfAendern && (
            <button
              type="button"
              onClick={() => uebernehmen({ paypal_secret_loeschen: true })}
              className="mt-1 text-xs text-status-dangerText underline"
            >
              {t("zahlungsverbindung.secret_loeschen")}
            </button>
          )}
        </div>
        {feld("paypal_webhook_id")}
        {darfAendern && (
          <div className="md:col-span-2">
            <button
              type="button"
              disabled={test.isPending || geaendert || daten.paypal_quelle === "fehlt"}
              onClick={() => test.mutate()}
              className="rounded-cid border border-ca px-3 py-1.5 text-sm font-medium text-ca hover:bg-cal disabled:opacity-40"
            >
              {t(test.isPending ? "zahlungsverbindung.testet" : "zahlungsverbindung.testen")}
            </button>
            {geaendert && (
              <p className="mt-1 text-xs text-text-tertiary">
                {t("zahlungsverbindung.erst_speichern")}
              </p>
            )}
            {test.data && (
              <p
                role="status"
                className={`mt-2 text-sm ${test.data.ok ? "text-status-successText" : "text-status-dangerText"}`}
              >
                {t(test.data.ok ? "zahlungsverbindung.test_ok" : "zahlungsverbindung.test_fehler", {
                  modus: t(`zahlungsverbindung.modus.${test.data.modus}`),
                })}
              </p>
            )}
            {test.isError && (
              <p className="mt-2 text-sm text-status-dangerText">
                {extractApiErrorMessage(test.error, t("zahlungsverbindung.fehler"))}
              </p>
            )}
          </div>
        )}
      </Karte>

      {darfAendern && (
        <div className="flex flex-wrap items-center gap-3">
          <button
            type="submit"
            disabled={!geaendert || aendern.isPending}
            className="rounded-cid bg-ca px-4 py-2 text-sm font-medium text-white hover:bg-cad disabled:opacity-40"
          >
            {t(aendern.isPending ? "zahlungsverbindung.speichert" : "zahlungsverbindung.speichern")}
          </button>
          {aendern.isSuccess && !geaendert && (
            <span role="status" className="text-sm text-status-successText">
              {t("zahlungsverbindung.gespeichert")}
            </span>
          )}
          {aendern.isError && (
            <span className="text-sm text-status-dangerText">
              {extractApiErrorMessage(aendern.error, t("zahlungsverbindung.fehler"))}
            </span>
          )}
        </div>
      )}
    </form>
  );
}

export default function ZahlungsverbindungPage() {
  const { t } = useTranslation("cotisations");
  const user = useAuthStore((s) => s.user);
  const darfAendern = hasRoleAtLeast(user, ROLE_LEVELS.super_admin);
  const verbindung = useZahlungsverbindung();

  return (
    <div className="max-w-4xl">
      <h1 className="text-xl font-bold text-text-primary">{t("zahlungsverbindung.titel")}</h1>
      <p className="mb-4 text-sm text-text-tertiary">{t("zahlungsverbindung.untertitel")}</p>
      {!darfAendern && (
        <p className="mb-4 rounded-cid-lg bg-bg-tertiary px-4 py-2 text-sm text-text-secondary">
          {t("zahlungsverbindung.nur_lesen")}
        </p>
      )}
      {verbindung.isLoading && (
        <p className="text-sm text-text-tertiary">{t("zahlungsverbindung.laedt")}</p>
      )}
      {verbindung.isError && (
        <p className="text-sm text-status-dangerText">{t("zahlungsverbindung.fehler_laden")}</p>
      )}
      {verbindung.data && <Formular daten={verbindung.data} darfAendern={darfAendern} />}
    </div>
  );
}

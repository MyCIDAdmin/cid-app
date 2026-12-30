/**
 * Datenschutz (Verwaltung › System) : Löschanträge bearbeiten und Personen anonymisieren
 * (Art. 17 DSGVO). Nur App-Administrator ; der Finanzdirektor sieht allein die Vorgänge mit
 * aufbewahrtem Namen zu Zahlungen und kann ihn mit Angabe eines Grundes öffnen.
 */
import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { ladeAuskunft, type Loeschvorgang, type Person } from "../../api/datenschutz";
import MitGrund from "../../components/datenschutz/MitGrund";
import PersonAnonymisieren from "../../components/datenschutz/PersonAnonymisieren";
import {
  useAblehnen,
  useArchiv,
  usePersonensuche,
  useVorgaenge,
  useVorschlaege,
} from "../../hooks/useDatenschutz";
import { hasRoleAtLeast, ROLE_LEVELS, useAuthStore } from "../../store/authStore";
import { extractApiErrorMessage } from "../../utils/apiError";
import { declencherTelechargement } from "../../utils/telechargement";
import { lokaleSprache } from "../../utils/datum";

const KARTE = "mb-4 rounded-cid-lg bg-bg-primary p-4 shadow-sm";
const KNOPF = "rounded-cid border border-ca px-3 py-1 text-xs font-medium text-ca";
const datum = (iso: string) => new Date(iso).toLocaleDateString(lokaleSprache());
const TAG = 86_400_000;

function PersonenListe({
  personen,
  onWahl,
}: {
  personen: Person[];
  onWahl: (person: Person) => void;
}) {
  const { t } = useTranslation("datenschutz");
  const auskunft = useMutation({
    mutationFn: ladeAuskunft,
    onSuccess: (blob) => declencherTelechargement(blob, "MyCID-Auskunft.zip"),
  });
  return (
    <ul className="mt-2 divide-y divide-text-tertiary/10">
      {personen.map((p) => (
        <li
          key={p.membre ?? p.user}
          className="flex flex-wrap items-center justify-between gap-2 py-2 text-sm"
        >
          <span className="min-w-0 break-words text-text-primary">
            {p.name}
            <span className="block text-xs text-text-tertiary">
              {[p.nummer, p.email].filter(Boolean).join(" · ")}
            </span>
          </span>
          <span className="flex flex-wrap gap-2">
            <button
              type="button"
              className={KNOPF}
              disabled={auskunft.isPending}
              onClick={() => auskunft.mutate(p)}
            >
              {t("auskunft")}
            </button>
            <button type="button" className={KNOPF} onClick={() => onWahl(p)}>
              {t("pruefen")}
            </button>
          </span>
        </li>
      ))}
    </ul>
  );
}

function Erledigt({ vorgang, darfOeffnen }: { vorgang: Loeschvorgang; darfOeffnen: boolean }) {
  const { t } = useTranslation("datenschutz");
  const archiv = useArchiv();
  const funde = Object.entries(vorgang.restfunde);
  return (
    <li className="py-3 text-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-text-primary">
          {t(`status.${vorgang.status}`)}
          {vorgang.entschieden_am && ` · ${datum(vorgang.entschieden_am)}`}
          <span className="block text-xs text-text-tertiary">
            {vorgang.person?.nummer || vorgang.person?.name}
            {vorgang.ablehnungsgrund && ` · ${vorgang.ablehnungsgrund}`}
            {vorgang.aufbewahren_bis &&
              ` · ${t("archiv_bis", { datum: datum(vorgang.aufbewahren_bis) })}`}
          </span>
        </span>
        {darfOeffnen && vorgang.archiv_vorhanden && !archiv.data && (
          <MitGrund
            knopf={t("archiv.oeffnen")}
            frage={t("archiv.frage")}
            laeuft={archiv.isPending}
            onAbsenden={(grund) => archiv.mutate({ id: vorgang.id, grund })}
          />
        )}
      </div>
      {funde.length > 0 && (
        <p className="mt-1 text-xs text-status-warningText">
          {t("restfunde")}{" "}
          {funde
            .map(([modell, n]) => `${t(`bereich.${modell.split(".")[0]}`, modell)} (${n})`)
            .join(", ")}
        </p>
      )}
      {archiv.isError && <p className="mt-1 text-xs text-status-dangerText">{t("fehler")}</p>}
      {archiv.data && (
        <div className="mt-2 rounded-cid bg-bg-tertiary p-3 text-sm text-text-primary">
          <p className="font-medium">{archiv.data.name}</p>
          <p>{archiv.data.anschrift}</p>
          <ul className="mt-1 text-xs text-text-secondary">
            {archiv.data.bestellungen.map((b) => (
              <li key={b.nummer}>
                {b.nummer}: {b.empfaenger}, {b.anschrift}
              </li>
            ))}
            {archiv.data.eingaenge.map((e, i) => (
              <li key={i}>
                {e.datum}: {e.text}
              </li>
            ))}
          </ul>
        </div>
      )}
    </li>
  );
}

export default function AdminDatenschutzPage() {
  const { t } = useTranslation("datenschutz");
  const user = useAuthStore((s) => s.user);
  const istAdmin = hasRoleAtLeast(user, ROLE_LEVELS.super_admin);
  // Datenschutz-Aufsicht : sieht alle Vorgänge, ändert nichts und öffnet kein Archiv.
  const nurAufsicht = !hasRoleAtLeast(user, ROLE_LEVELS.dir_financier);
  const vorgaenge = useVorgaenge();
  const [suche, setSuche] = useState("");
  const treffer = usePersonensuche(istAdmin ? suche : "");
  const [zeigeVorschlaege, setZeigeVorschlaege] = useState(false);
  const vorschlaege = useVorschlaege(istAdmin && zeigeVorschlaege);
  const [person, setPerson] = useState<Person | null>(null);
  const [fertig, setFertig] = useState(false);
  const ablehnen = useAblehnen();

  const offen = vorgaenge.data?.filter((v) => v.status === "beantragt") ?? [];
  const erledigt = vorgaenge.data?.filter((v) => v.status !== "beantragt") ?? [];

  function waehle(p: Person) {
    setFertig(false);
    setPerson(p);
    window.scrollTo?.({ top: 0, behavior: "smooth" });
  }

  return (
    <div>
      <h1 className="mb-1 text-xl font-semibold text-text-primary">{t("titel")}</h1>
      <p className="mb-4 max-w-prose text-sm text-text-tertiary">
        {t(nurAufsicht ? "intro_aufsicht" : istAdmin ? "intro" : "intro_finanzen")}
      </p>
      {fertig && (
        <p
          role="status"
          className="mb-4 rounded-cid bg-status-successBg p-3 text-sm text-status-successText"
        >
          {t("erledigt_meldung")}
        </p>
      )}
      {person && (
        <PersonAnonymisieren
          key={person.membre ?? person.user}
          person={person}
          onAbbrechen={() => setPerson(null)}
          onFertig={() => {
            setPerson(null);
            setSuche("");
            setFertig(true);
          }}
        />
      )}
      {vorgaenge.isError && <p className="text-sm text-status-dangerText">{t("fehler")}</p>}

      {(istAdmin || nurAufsicht) && (
        <>
          <section className={KARTE}>
            <h2 className="text-sm font-bold text-text-primary">
              {t("offen.titel")} ({offen.length})
            </h2>
            {offen.length === 0 && <p className="text-xs text-text-tertiary">{t("offen.leer")}</p>}
            {ablehnen.isError && (
              <p className="text-xs text-status-dangerText">
                {extractApiErrorMessage(ablehnen.error, t("fehler"))}
              </p>
            )}
            <ul className="divide-y divide-text-tertiary/10">
              {offen.map((v) => (
                <li key={v.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                  <span className="min-w-0 text-sm text-text-primary">
                    {v.person?.name}
                    <span
                      className={`block text-xs ${
                        new Date(v.frist).getTime() - Date.now() < 7 * TAG
                          ? "font-medium text-status-dangerText"
                          : "text-text-tertiary"
                      }`}
                    >
                      {t("offen.frist", { datum: datum(v.frist) })}
                      {v.grund && ` · ${v.grund}`}
                    </span>
                  </span>
                  {istAdmin && (
                    <span className="flex flex-wrap gap-2">
                      {v.person && (
                        <button type="button" className={KNOPF} onClick={() => waehle(v.person!)}>
                          {t("pruefen")}
                        </button>
                      )}
                      <MitGrund
                        knopf={t("offen.ablehnen")}
                        frage={t("offen.ablehnen_frage")}
                        laeuft={ablehnen.isPending}
                        onAbsenden={(grund) => ablehnen.mutate({ id: v.id, grund })}
                      />
                    </span>
                  )}
                </li>
              ))}
            </ul>
          </section>

          {istAdmin && (
            <section className={KARTE}>
              <h2 className="text-sm font-bold text-text-primary">{t("suche.titel")}</h2>
              <input
                type="search"
                value={suche}
                onChange={(e) => setSuche(e.target.value)}
                aria-label={t("suche.feld")}
                placeholder={t("suche.feld")}
                className="mt-2 block w-full max-w-sm rounded-cid border border-text-tertiary/30 bg-bg-primary px-3 py-2 text-sm"
              />
              {treffer.data?.length === 0 && (
                <p className="mt-2 text-xs text-text-tertiary">{t("suche.leer")}</p>
              )}
              {suche.trim().length >= 2 && treffer.data && (
                <PersonenListe personen={treffer.data} onWahl={waehle} />
              )}
              <button
                type="button"
                aria-expanded={zeigeVorschlaege}
                onClick={() => setZeigeVorschlaege((z) => !z)}
                className="mt-3 text-xs font-medium text-ca"
              >
                {t("vorschlaege.zeigen")}
              </button>
              {zeigeVorschlaege && vorschlaege.data && (
                <>
                  <p className="mt-2 text-xs text-text-tertiary">
                    {t(vorschlaege.data.length ? "vorschlaege.hinweis" : "vorschlaege.leer")}
                  </p>
                  <PersonenListe personen={vorschlaege.data} onWahl={waehle} />
                </>
              )}
            </section>
          )}
        </>
      )}

      <section className={KARTE}>
        <h2 className="text-sm font-bold text-text-primary">{t("erledigt.titel")}</h2>
        {vorgaenge.data && erledigt.length === 0 && (
          <p className="text-xs text-text-tertiary">{t("erledigt.leer")}</p>
        )}
        <ul className="divide-y divide-text-tertiary/10">
          {erledigt.map((v) => (
            <Erledigt key={v.id} vorgang={v} darfOeffnen={!nurAufsicht} />
          ))}
        </ul>
      </section>
    </div>
  );
}

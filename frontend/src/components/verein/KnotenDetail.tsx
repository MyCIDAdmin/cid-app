/** Einzelnes Kästchen : alle Aufgaben, Amtszeit, Vertretung, Nachricht schreiben oder bewerben. */
import { useId, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate } from "react-router-dom";
import { IconMessageCircle, IconX } from "@tabler/icons-react";

import { useCreerConversation } from "../../hooks/useCommunaute";
import { hintergrundKlick, useEscapeSchliessen } from "../../hooks/useEscapeSchliessen";
import { useBewerben } from "../../hooks/useVerein";
import { useAuthStore } from "../../store/authStore";
import type { OrgaKnoten, OrgaPerson } from "../../types/verein";
import { extractApiErrorMessage } from "../../utils/apiError";
import { aufgabenVon, titelVon } from "../../utils/organigramm";
import PersonBild from "./PersonBild";

interface Props {
  knoten: OrgaKnoten;
  kannBewerben: boolean;
  /** Vorschau in der Verwaltung : nichts absenden. */
  vorschau?: boolean;
  onClose: () => void;
}

const FELD = "w-full rounded-cid border border-text-tertiary/30 bg-bg-primary px-2 py-1.5 text-sm";
const KNOPF =
  "inline-flex items-center gap-1.5 rounded-cid bg-ca px-3 py-2 text-sm font-medium text-white hover:bg-cad disabled:opacity-50";

function datum(iso: string, sprache: string): string {
  return new Date(`${iso}T00:00:00`).toLocaleDateString(sprache);
}

function Bewerbung({ knoten, kannBewerben }: { knoten: OrgaKnoten; kannBewerben: boolean }) {
  const { t } = useTranslation("verein");
  const angemeldet = useAuthStore((s) => s.isAuthenticated);
  const senden = useBewerben();
  const [nachricht, setNachricht] = useState("");
  const [verfuegbarkeit, setVerfuegbarkeit] = useState("");
  const id = useId();

  if (knoten.stelle) {
    return (
      <Link to={angemeldet ? "/projets?tab=hilfe" : "/hilfe-oeffentlich"} className={KNOPF}>
        {t("bewerbung.zur_ausschreibung")}
      </Link>
    );
  }
  if (knoten.ausschreibung !== "initiativ") return null;
  if (!kannBewerben) {
    return (
      <p className="text-sm text-text-secondary">
        {t("bewerbung.nur_mitglieder")}{" "}
        <Link
          to={angemeldet ? "/mon-adhesion" : "/login"}
          className="font-medium text-ca underline"
        >
          {t(angemeldet ? "bewerbung.mitglied_werden" : "bewerbung.anmelden")}
        </Link>
      </p>
    );
  }
  if (senden.isSuccess) {
    return (
      <p
        role="status"
        className="rounded-cid bg-status-successBg p-3 text-sm text-status-successText"
      >
        {t("bewerbung.gesendet")}
      </p>
    );
  }
  function absenden(e: FormEvent) {
    e.preventDefault();
    senden.mutate({ id: knoten.id, nachricht: nachricht.trim(), verfuegbarkeit });
  }
  return (
    <form onSubmit={absenden} className="space-y-3">
      <h3 className="text-sm font-bold text-text-primary">{t("bewerbung.titel")}</h3>
      <div>
        <label htmlFor={`${id}-n`} className="block text-xs font-medium text-text-secondary">
          {t("bewerbung.nachricht")}
        </label>
        <textarea
          id={`${id}-n`}
          value={nachricht}
          onChange={(e) => setNachricht(e.target.value)}
          rows={4}
          maxLength={2000}
          required
          className={FELD}
        />
      </div>
      <div>
        <label htmlFor={`${id}-v`} className="block text-xs font-medium text-text-secondary">
          {t("bewerbung.verfuegbarkeit")}
        </label>
        <input
          id={`${id}-v`}
          value={verfuegbarkeit}
          onChange={(e) => setVerfuegbarkeit(e.target.value)}
          maxLength={200}
          className={FELD}
        />
      </div>
      {senden.isError && (
        <p role="alert" className="text-sm text-status-dangerText">
          {extractApiErrorMessage(senden.error, t("fehler"))}
        </p>
      )}
      <button type="submit" disabled={senden.isPending || !nachricht.trim()} className={KNOPF}>
        {t("bewerbung.senden")}
      </button>
    </form>
  );
}

function NachrichtKnopf({ person }: { person: OrgaPerson }) {
  const { t } = useTranslation("verein");
  const navigate = useNavigate();
  const starten = useCreerConversation();
  if (!person.kontakt) return null;
  const membre = person.kontakt;
  return (
    <div>
      <button
        type="button"
        disabled={starten.isPending}
        onClick={() =>
          starten.mutate(membre, { onSuccess: (c) => navigate(`/chats/direkt/${c.id}`) })
        }
        className="inline-flex items-center gap-1.5 rounded-cid border border-ca px-3 py-1.5 text-sm font-medium text-ca hover:bg-cal disabled:opacity-50"
      >
        <IconMessageCircle size={16} />
        {t("detail.nachricht", { name: person.name })}
      </button>
      {starten.isError && (
        <p role="alert" className="mt-1 text-sm text-status-dangerText">
          {extractApiErrorMessage(starten.error, t("fehler"))}
        </p>
      )}
    </div>
  );
}

export default function KnotenDetail({ knoten, kannBewerben, vorschau = false, onClose }: Props) {
  const { t, i18n } = useTranslation(["verein", "common"]);
  const titelId = useId();
  useEscapeSchliessen(onClose);
  const sprache = i18n.language;
  const frei = knoten.art === "frei";
  const aufgaben = aufgabenVon(knoten, sprache);
  const { amtszeit_von: von, amtszeit_bis: bis, person, vertretung } = knoten;

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-black/40 p-4"
      {...hintergrundKlick(onClose)}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby={titelId}
        className="my-4 w-full max-w-lg space-y-4 rounded-cid-lg bg-bg-primary p-5 shadow-lg"
      >
        <div className="flex items-start gap-4">
          {(knoten.art !== "bereich" || knoten.besetzt) && (
            <PersonBild name={person?.name} foto={person?.foto} frei={frei} gross />
          )}
          <div className="min-w-0 flex-1">
            <h2 id={titelId} className="break-words text-lg font-bold text-text-primary">
              {titelVon(knoten, sprache)}
            </h2>
            {person && <p className="text-sm text-text-secondary">{person.name}</p>}
            {knoten.besetzt && !person && (
              <p className="text-sm text-text-tertiary">{t("detail.name_verborgen")}</p>
            )}
            {frei && <p className="text-sm font-semibold text-ca">{t("kasten.frei")}</p>}
            {(von || bis) && (
              <p className="mt-1 text-xs text-text-tertiary">
                {von && bis
                  ? t("detail.amtszeit", { von: datum(von, sprache), bis: datum(bis, sprache) })
                  : von
                    ? t("detail.amtszeit_seit", { von: datum(von, sprache) })
                    : t("detail.amtszeit_bis", { bis: datum(bis!, sprache) })}
              </p>
            )}
            {vertretung && (
              <p className="mt-1 text-xs text-text-tertiary">
                {t("detail.vertretung", { name: vertretung.name })}
              </p>
            )}
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label={t("common:action.fermer")}
            className="rounded p-1 text-text-tertiary hover:text-text-primary"
          >
            <IconX size={20} />
          </button>
        </div>
        {aufgaben.length > 0 && (
          <section>
            <h3 className="mb-1 text-sm font-bold text-text-primary">{t("detail.aufgaben")}</h3>
            <ul className="list-disc space-y-1 pl-5 text-sm text-text-secondary">
              {aufgaben.map((a, i) => (
                <li key={i} className="break-words">
                  {a}
                </li>
              ))}
            </ul>
          </section>
        )}
        {!vorschau && person && <NachrichtKnopf person={person} />}
        {!vorschau && vertretung && <NachrichtKnopf person={vertretung} />}
        {!vorschau && frei && <Bewerbung knoten={knoten} kannBewerben={kannBewerben} />}
      </div>
    </div>
  );
}

/** Verwaltung des Organigramms : Entwurf bearbeiten, Vorschau, veröffentlichen, frühere Stände. */
import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { IconArrowDown, IconArrowUp, IconPencil, IconPlus, IconTrash } from "@tabler/icons-react";

import ConfirmDialog from "../../components/ui/ConfirmDialog";
import TabLeiste from "../../components/ui/TabLeiste";
import KnotenEditor from "../../components/verein/KnotenEditor";
import OrganigrammAnzeige from "../../components/verein/OrganigrammAnzeige";
import PersonBild from "../../components/verein/PersonBild";
import {
  useEntwurf,
  useFreigabe,
  useKnotenLoeschen,
  useKnotenVerschieben,
  useStaende,
  useVeroeffentlichen,
  useWiederherstellen,
} from "../../hooks/useVerein";
import { usePageAccess } from "../../hooks/useRbac";
import type { Knoten, OrgaStand } from "../../types/verein";
import { extractApiErrorMessage } from "../../utils/apiError";
import { baueBaum, mitTiefe, titelVon } from "../../utils/organigramm";

const SYMBOL =
  "rounded-cid p-2 text-text-secondary hover:bg-bg-tertiary hover:text-ca disabled:opacity-30";

type Reiter = "bearbeiten" | "vorschau" | "staende";

function Zeile({
  k,
  tiefe,
  erste,
  letzte,
  onBearbeiten,
  onDarunter,
  onLoeschen,
  darfBearbeiten,
}: {
  k: Knoten;
  tiefe: number;
  erste: boolean;
  letzte: boolean;
  onBearbeiten: () => void;
  onDarunter: () => void;
  onLoeschen: () => void;
  darfBearbeiten: boolean;
}) {
  const { t, i18n } = useTranslation("verein");
  const verschieben = useKnotenVerschieben();
  const titel = titelVon(k, i18n.language);
  const p = k.person_detail;
  const abgelaufen = k.amtszeit_bis !== null && new Date(`${k.amtszeit_bis}T23:59:59`) < new Date();
  return (
    <li
      className={`flex flex-wrap items-center gap-2 rounded-cid border bg-bg-primary p-2 ${
        k.art === "frei" ? "border-dashed border-ca" : "border-text-tertiary/20"
      }`}
      style={{ marginLeft: `${Math.min(tiefe, 5) * 14}px` }}
    >
      <PersonBild name={p?.name} foto={p?.foto} frei={k.art === "frei"} />
      <div className="min-w-0 flex-1 basis-40">
        <p className="break-words text-sm font-semibold text-text-primary">{titel}</p>
        <p className="break-words text-xs text-text-secondary">
          {p ? p.name : t(k.art === "frei" ? `ausschreibung.${k.ausschreibung}` : `art.${k.art}`)}
          {p && ` · ${t(`zustimmung.${p.sichtbarkeit}`)}`}
        </p>
        {abgelaufen && (
          <p className="text-xs font-medium text-status-warningText">{t("admin.abgelaufen")}</p>
        )}
        {k.angenommen.length > 0 && (
          <p className="text-xs font-medium text-status-successText">{t("admin.zusage_da")}</p>
        )}
      </div>
      {darfBearbeiten && (
        <div className="flex flex-wrap">
          <button
            type="button"
            disabled={erste || verschieben.isPending}
            onClick={() => verschieben.mutate({ id: k.id, richtung: "hoch" })}
            aria-label={t("admin.hoch", { titel })}
            className={SYMBOL}
          >
            <IconArrowUp size={18} />
          </button>
          <button
            type="button"
            disabled={letzte || verschieben.isPending}
            onClick={() => verschieben.mutate({ id: k.id, richtung: "runter" })}
            aria-label={t("admin.runter", { titel })}
            className={SYMBOL}
          >
            <IconArrowDown size={18} />
          </button>
          <button
            type="button"
            onClick={onDarunter}
            aria-label={t("admin.darunter", { titel })}
            title={t("admin.darunter", { titel })}
            className={SYMBOL}
          >
            <IconPlus size={18} />
          </button>
          <button
            type="button"
            onClick={onBearbeiten}
            aria-label={t("admin.bearbeiten", { titel })}
            className={SYMBOL}
          >
            <IconPencil size={18} />
          </button>
          <button
            type="button"
            onClick={onLoeschen}
            aria-label={t("admin.loeschen", { titel })}
            className={SYMBOL}
          >
            <IconTrash size={18} />
          </button>
        </div>
      )}
    </li>
  );
}

function Staende({ darfWiederherstellen }: { darfWiederherstellen: boolean }) {
  const { t, i18n } = useTranslation("verein");
  const { data: staende = [], isLoading } = useStaende(true);
  const wiederherstellen = useWiederherstellen();
  const [frage, setFrage] = useState<OrgaStand | null>(null);
  if (staende.length === 0) {
    return (
      <p className="text-sm text-text-secondary">{t(isLoading ? "laedt" : "admin.kein_stand")}</p>
    );
  }
  return (
    <>
      <ul className="space-y-2">
        {staende.map((s, i) => (
          <li
            key={s.id}
            className="flex flex-wrap items-center justify-between gap-2 rounded-cid bg-bg-primary p-3 shadow-sm"
          >
            <div className="min-w-0">
              <p className="text-sm font-semibold text-text-primary">
                {t("admin.stand_zeile", {
                  nummer: s.nummer,
                  datum: new Date(s.veroeffentlicht_am).toLocaleString(i18n.language, {
                    dateStyle: "medium",
                    timeStyle: "short",
                  }),
                })}
                {i === 0 && ` · ${t("admin.sichtbar")}`}
              </p>
              <p className="break-words text-xs text-text-secondary">
                {[s.von, t("admin.kaestchen", { count: s.anzahl }), s.notiz]
                  .filter(Boolean)
                  .join(" · ")}
              </p>
            </div>
            {darfWiederherstellen && (
              <button
                type="button"
                disabled={wiederherstellen.isPending}
                onClick={() => setFrage(s)}
                className="rounded-cid border border-ca px-3 py-1.5 text-sm font-medium text-ca hover:bg-cal"
              >
                {t("admin.wiederherstellen")}
              </button>
            )}
          </li>
        ))}
      </ul>
      {wiederherstellen.isSuccess && (
        <p role="status" className="mt-3 text-sm text-status-successText">
          {t("admin.wiederhergestellt")}
        </p>
      )}
      <ConfirmDialog
        open={frage !== null}
        title={t("admin.wiederherstellen")}
        message={t("admin.wiederherstellen_frage")}
        confirmLabel={t("admin.wiederherstellen")}
        onCancel={() => setFrage(null)}
        onConfirm={() => {
          if (frage) wiederherstellen.mutate(frage.id);
          setFrage(null);
        }}
      />
    </>
  );
}

export default function AdminOrganigrammPage() {
  const { t, i18n } = useTranslation("verein");
  const { data, isLoading, isError } = useEntwurf();
  const loeschen = useKnotenLoeschen();
  const veroeffentlichen = useVeroeffentlichen();
  const freigabe = useFreigabe();
  const { modifiable: darfBearbeiten } = usePageAccess("page_organigramm");
  const { modifiable: darfVeroeffentlichen } = usePageAccess("page_organigramm_veroeffentlichen");
  const [reiter, setReiter] = useState<Reiter>("bearbeiten");
  const [oeffentlich, setOeffentlich] = useState(true);
  const [editor, setEditor] = useState<{ knoten: Knoten | null; parent: string | null } | null>(
    null,
  );
  const [loescht, setLoescht] = useState<Knoten | null>(null);
  const [notiz, setNotiz] = useState("");

  const knoten = useMemo(() => data?.knoten ?? [], [data]);
  const baum = useMemo(() => baueBaum(knoten), [knoten]);
  const zeilen = useMemo(() => mitTiefe(baum), [baum]);
  const nachId = useMemo(() => new Map(zeilen.map((z) => [z.knoten.id, z.knoten])), [zeilen]);
  const fehler = loeschen.error ?? veroeffentlichen.error ?? freigabe.error;

  return (
    <div>
      <h1 className="text-xl font-bold text-text-primary">{t("admin.titel")}</h1>
      <p className="mb-4 mt-1 text-sm text-text-secondary">{t("admin.untertitel")}</p>

      {data && (
        <div className="mb-5 flex flex-wrap items-end gap-3 rounded-cid-lg bg-bg-primary p-4 shadow-sm">
          <p className="min-w-0 flex-1 basis-60 text-sm font-medium text-text-primary">
            {data.geaendert
              ? t("admin.geaendert")
              : data.stand
                ? t("admin.aktuell", {
                    datum: new Date(data.stand.veroeffentlicht_am).toLocaleDateString(
                      i18n.language,
                    ),
                  })
                : t("admin.leer")}
          </p>
          {data.geaendert && knoten.length > 0 && darfVeroeffentlichen && (
            <>
              <input
                value={notiz}
                onChange={(e) => setNotiz(e.target.value)}
                maxLength={200}
                aria-label={t("admin.notiz")}
                placeholder={t("admin.notiz")}
                className="min-w-0 flex-1 basis-48 rounded-cid border border-text-tertiary/30 bg-bg-primary px-2 py-2 text-sm"
              />
              <button
                type="button"
                disabled={veroeffentlichen.isPending}
                onClick={() => veroeffentlichen.mutate(notiz, { onSuccess: () => setNotiz("") })}
                className="rounded-cid bg-ca px-4 py-2 text-sm font-medium text-white hover:bg-cad disabled:opacity-50"
              >
                {t("admin.veroeffentlichen")}
              </button>
            </>
          )}
          {data.geaendert &&
            darfBearbeiten &&
            !darfVeroeffentlichen &&
            (freigabe.isSuccess ? (
              <p role="status" className="text-sm text-status-successText">
                {t("admin.freigabe_gesendet")}
              </p>
            ) : (
              <button
                type="button"
                disabled={freigabe.isPending}
                onClick={() => freigabe.mutate()}
                className="rounded-cid border border-ca px-4 py-2 text-sm font-medium text-ca hover:bg-cal disabled:opacity-50"
              >
                {t("admin.freigabe")}
              </button>
            ))}
        </div>
      )}
      {!darfBearbeiten && (
        <p className="mb-3 text-sm text-text-secondary">{t("admin.nur_lesen")}</p>
      )}
      {fehler && (
        <p role="alert" className="mb-3 text-sm text-status-dangerText">
          {extractApiErrorMessage(fehler, t("fehler"))}
        </p>
      )}

      <TabLeiste
        ariaLabel={t("admin.titel")}
        tabs={(["bearbeiten", "vorschau", "staende"] as const).map((r) => ({
          id: r,
          label: t(`admin.reiter.${r}`),
        }))}
        aktiv={reiter}
        onChange={(r) => setReiter(r as Reiter)}
      />

      {reiter === "bearbeiten" && (
        <>
          {darfBearbeiten && (
            <button
              type="button"
              onClick={() => setEditor({ knoten: null, parent: null })}
              className="mb-3 inline-flex items-center gap-1.5 rounded-cid border border-ca px-3 py-2 text-sm font-medium text-ca hover:bg-cal"
            >
              <IconPlus size={16} />
              {t("admin.neu")}
            </button>
          )}
          {zeilen.length === 0 ? (
            <p className="text-sm text-text-secondary">
              {isLoading ? t("laedt") : isError ? t("fehler") : t("admin.anfang")}
            </p>
          ) : (
            <ul className="space-y-2">
              {zeilen.map(({ knoten: k, tiefe }) => {
                const geschwister = (k.parent && nachId.get(k.parent)?.kinder) || baum;
                return (
                  <Zeile
                    key={k.id}
                    k={k}
                    tiefe={tiefe}
                    erste={geschwister[0].id === k.id}
                    letzte={geschwister[geschwister.length - 1].id === k.id}
                    onBearbeiten={() => setEditor({ knoten: k, parent: k.parent })}
                    onDarunter={() => setEditor({ knoten: null, parent: k.id })}
                    onLoeschen={() => setLoescht(k)}
                    darfBearbeiten={darfBearbeiten}
                  />
                );
              })}
            </ul>
          )}
        </>
      )}

      {reiter === "vorschau" && (
        <>
          <label className="mb-4 flex items-center gap-2 text-sm text-text-primary">
            <input
              type="checkbox"
              checked={oeffentlich}
              onChange={(e) => setOeffentlich(e.target.checked)}
              className="accent-ca"
            />
            {t("admin.vorschau_oeffentlich")}
          </label>
          <OrganigrammAnzeige entwurf oeffentlich={oeffentlich} />
        </>
      )}

      {reiter === "staende" && <Staende darfWiederherstellen={darfVeroeffentlichen} />}

      {editor && (
        <KnotenEditor
          knoten={editor.knoten}
          parent={editor.parent}
          alle={knoten}
          onClose={() => setEditor(null)}
        />
      )}
      <ConfirmDialog
        open={loescht !== null}
        danger
        title={t("admin.loeschen_titel")}
        message={t("admin.loeschen_frage", {
          titel: loescht ? titelVon(loescht, i18n.language) : "",
        })}
        confirmLabel={t("admin.loeschen_ja")}
        onCancel={() => setLoescht(null)}
        onConfirm={() => {
          if (loescht) loeschen.mutate(loescht.id);
          setLoescht(null);
        }}
      />
    </div>
  );
}

/**
 * Activation/désactivation des emails de notification, par module (ajoutée le 2026-09-19,
 * demande utilisateur : "Die Mail benachrichtigung muss vom App Admin verwaltbar sein. Es muss
 * möglich sein für Funktionalitäten die Mail benachtigung einzustellen oder zu aktivieren").
 * Granularité PAR MODULE (pas par type de notification individuel), décision actée avec
 * l'utilisateur (AskUserQuestion, "Pro Modul"). Réservée à l'Administrateur App, même gate que
 * ParametresNotificationPermission côté API.
 *
 * Ne désactive jamais les notifications in-app correspondantes (toujours créées, voir la cloche
 * de notifications) — seul l'envoi d'email est concerné, voir le texte d'introduction de la page.
 */
import { useTranslation } from "react-i18next";

import {
  useModifierParametresNotification,
  useParametresNotification,
} from "../../hooks/useNotifications";
import { usePageAccess } from "../../hooks/useRbac";
import { MAIL_MODI, MODULES_NOTIFIABLES } from "../../types/notification";
import type { MailModus, ModuleNotifiable } from "../../types/notification";
import { extractApiErrorMessage } from "../../utils/apiError";

function Schalter({
  an,
  label,
  gesperrt,
  hinweis,
  onClick,
}: {
  an: boolean;
  label: string;
  gesperrt: boolean;
  hinweis: string;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={an}
      aria-label={label}
      disabled={gesperrt}
      title={hinweis}
      onClick={onClick}
      className={`relative inline-flex h-6 w-11 shrink-0 items-center rounded-full border transition-colors disabled:opacity-40 ${
        an ? "border-ca bg-ca" : "border-text-tertiary bg-bg-tertiary"
      }`}
    >
      <span
        className={`h-5 w-5 rounded-full bg-white shadow transition-transform ${
          an ? "translate-x-5" : "translate-x-0.5"
        }`}
      />
    </button>
  );
}

export default function ParametresNotificationPage() {
  const { t } = useTranslation(["notifications", "common"]);
  // task #216 : GET=lecture, PATCH=écriture côté backend (page_notifications_params) — seule
  // l'action de bascule (toggleModule, ci-dessous) est une action d'écriture sur cette page.
  const { accessible, modifiable } = usePageAccess("page_notifications_params");
  const { data, isLoading, isError } = useParametresNotification();
  const modifierMutation = useModifierParametresNotification();

  function toggleModule(module: ModuleNotifiable, valeurActuelle: boolean) {
    modifierMutation.mutate({ [`email_${module}`]: !valeurActuelle });
  }

  return (
    <div>
      <h1 className="mb-1 text-xl font-bold text-text-primary">{t("parametres.titre")}</h1>
      <p className="mb-4 text-sm text-text-secondary">{t("parametres.description")}</p>

      {accessible && !modifiable && (
        <p className="mb-4 rounded-cid-lg bg-bg-tertiary px-4 py-2 text-sm text-text-secondary">
          {t("common:acces.lecture_seule_banniere")}
        </p>
      )}

      {isLoading && <p className="text-sm text-text-tertiary">{t("parametres.chargement")}</p>}
      {isError && (
        <p className="text-sm text-status-dangerText">{t("parametres.erreur_chargement")}</p>
      )}
      {modifierMutation.isError && (
        <p className="mb-3 text-sm text-status-dangerText">
          {extractApiErrorMessage(modifierMutation.error, t("parametres.erreur_action"))}
        </p>
      )}

      {data && data.mails_heute !== null && (
        <p className="mb-4 rounded-cid-lg bg-bg-primary px-4 py-3 text-sm text-text-primary shadow-sm">
          {t("parametres.mails_heute", { count: data.mails_heute })}
        </p>
      )}

      {data && (
        <div className="divide-y divide-text-tertiary/10 rounded-cid-lg bg-bg-primary shadow-sm">
          {MODULES_NOTIFIABLES.map((module) => {
            const champ = `email_${module}` as const;
            const actif = data[champ];
            return (
              <div key={module} className="flex items-center justify-between gap-4 px-4 py-3">
                <div>
                  <div className="text-sm font-medium text-text-primary">
                    {t(`parametres.module.${module}`)}
                  </div>
                  <div className="text-xs text-text-tertiary">
                    {t(`parametres.module_description.${module}`)}
                  </div>
                </div>
                <Schalter
                  an={actif}
                  label={t(`parametres.module.${module}`)}
                  gesperrt={modifierMutation.isPending || !modifiable}
                  hinweis={!modifiable ? t("common:acces.lecture_seule_tooltip") : ""}
                  onClick={() => toggleModule(module, actif)}
                />
              </div>
            );
          })}
        </div>
      )}

      {data && (
        <section className="mt-6">
          <h2 className="mb-1 text-base font-semibold text-text-primary">
            {t("parametres.anlaesse.titre")}
          </h2>
          <p className="mb-1 text-sm text-text-secondary">{t("parametres.anlaesse.description")}</p>
          <p className="mb-3 text-sm text-text-secondary">{t("parametres.anlaesse.immer")}</p>
          <div className="divide-y divide-text-tertiary/10 rounded-cid-lg bg-bg-primary shadow-sm">
            {data.anlaesse.map(({ id, modul, modus }) => {
              // Ist das ganze Modul aus, bewirkt die einzelne Auswahl nichts.
              const modulAus = data[`email_${modul}` as `email_${ModuleNotifiable}`] === false;
              return (
                <div
                  key={id}
                  className="flex flex-col gap-2 px-4 py-3 sm:flex-row sm:items-center sm:justify-between sm:gap-4"
                >
                  <div className="min-w-0">
                    <div className="text-sm font-medium text-text-primary">
                      {t(`parametres.anlaesse.${id}`)}
                    </div>
                    <div className="text-xs text-text-tertiary">
                      {t(`parametres.module.${modul}`)}
                      {modulAus && ` · ${t("parametres.anlaesse.modul_aus")}`}
                    </div>
                  </div>
                  <select
                    value={modus}
                    aria-label={t(`parametres.anlaesse.${id}`)}
                    disabled={modifierMutation.isPending || !modifiable || modulAus}
                    title={!modifiable ? t("common:acces.lecture_seule_tooltip") : ""}
                    onChange={(e) =>
                      modifierMutation.mutate({ anlaesse: { [id]: e.target.value as MailModus } })
                    }
                    className="w-full shrink-0 rounded-cid border border-text-tertiary/30 bg-bg-primary px-3 py-2 text-sm text-text-primary disabled:opacity-40 sm:w-64"
                  >
                    {MAIL_MODI.map((m) => (
                      <option key={m} value={m}>
                        {t(`parametres.anlaesse.modus.${m}`)}
                      </option>
                    ))}
                  </select>
                </div>
              );
            })}
          </div>
        </section>
      )}
    </div>
  );
}

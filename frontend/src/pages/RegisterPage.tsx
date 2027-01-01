/**
 * Page d'inscription (mockup #sc-register, FDD §3.1/F-002, AHM-47/AHM-50).
 *
 * Reprend désormais le formulaire complet du mockup : au-delà du compte de
 * connexion, la fiche Membre (identité, CIN, contact, adresse en Allemagne)
 * est saisie dès l'inscription — elle est créée côté backend en même temps
 * que le compte, statut `en_attente` (RegisterSerializer). Trois étapes :
 * formulaire -> confirmation du code reçu par email -> succès. Le compte
 * est actif dès que le code est confirmé, sans validation par RH/Admin.
 * La connexion renvoie ici avec `state.bestaetigen` (email) : l'étape du code
 * s'ouvre alors directement.
 */
import { useEffect, useState } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { Link, useLocation, useSearchParams } from "react-router-dom";
import { z } from "zod";

import {
  confirmRegistration,
  register as registerCompte,
  resendRegistrationCode,
} from "../api/auth";
import DatenschutzhinweisModal from "../components/auth/DatenschutzhinweisModal";
import MenschFalle from "../components/auth/MenschFalle";
import BrandLogo from "../components/ui/BrandLogo";
import { useEinladung } from "../hooks/useAdhesions";
import { useMensch } from "../hooks/useMensch";
import { BUNDESLANDER } from "../types/membre";
import { istVolljaehrig } from "../utils/alter";
import { extractApiErrorMessage } from "../utils/apiError";

const registerSchema = z
  .object({
    prenom: z.string().min(1),
    nom: z.string().min(1),
    date_naissance: z.string().min(1).refine(istVolljaehrig, "unter_18"),
    sexe: z.enum(["homme", "femme", "non_renseigne"]),
    cin: z.string().optional(),
    passeport: z.string().optional(),
    email: z.string().min(1).email(),
    telephone: z.string().min(1),
    adresse_de: z.string().min(1),
    code_postal_de: z.string().optional(),
    ville_de: z.string().min(1),
    land_de: z.string().optional(),
    ville_origine_tn: z.string().optional(),
    gouvernorat_tn: z.string().optional(),
    password: z.string().min(10),
    confirmPassword: z.string().min(1),
    langue_preferee: z.enum(["fr", "de", "ar"]),
    consentement_rgpd: z.literal(true),
    volljaehrig: z.literal(true),
  })
  .refine((values) => values.password === values.confirmPassword, {
    path: ["confirmPassword"],
    message: "mismatch",
  });
// CIN/passeport facultatifs à l'inscription depuis le 2026-10-06 (point 1.1) — exigés seulement
// au moment de devenir membre (voir MonAdhesionPage, erreur `profil_incomplet`).

type FormValues = z.infer<typeof registerSchema>;

const codeSchema = z.object({ code: z.string().length(6) });
type CodeValues = z.infer<typeof codeSchema>;

function Champ({
  label,
  htmlFor,
  requis,
  erreur,
  children,
}: {
  label: string;
  htmlFor: string;
  requis?: boolean;
  erreur?: string;
  children: React.ReactNode;
}) {
  return (
    <div>
      <label htmlFor={htmlFor} className="mb-1 block text-xs font-medium text-text-secondary">
        {label}
        {requis && <span className="text-status-dangerText"> *</span>}
      </label>
      {children}
      {erreur && <p className="mt-1 text-xs text-status-dangerText">{erreur}</p>}
    </div>
  );
}

const champClasses =
  "w-full rounded-cid border border-text-tertiary/20 px-3 py-2 text-sm outline-none focus:border-ca";

type Step = "form" | "confirm" | "success";

export default function RegisterPage() {
  const { t } = useTranslation("auth");
  // Relaie `location.state.from` vers /login (voir docstring LoginPage.tsx / RequireAuth.tsx) —
  // un visiteur arrivé ici depuis /login (lui-même renvoyé depuis une page protégée) doit
  // retrouver cette même destination une fois son compte validé et connecté, pas /dashboard.
  const location = useLocation();
  // Einladung ins Familienpaket (R35) : Link /register?einladung=<token> füllt Name und E-Mail vor ;
  // die Adresse bleibt fest, weil die Einladung an sie gebunden ist.
  const [parameter] = useSearchParams();
  const einladungToken = parameter.get("einladung") ?? "";
  const einladung = useEinladung(einladungToken);
  const zuBestaetigen = (location.state as { bestaetigen?: string } | null)?.bestaetigen ?? "";
  const { mitPruefung, falle } = useMensch();

  const [step, setStep] = useState<Step>(zuBestaetigen ? "confirm" : "form");
  const [emailInscrit, setEmailInscrit] = useState(zuBestaetigen);
  const [erreurServeur, setErreurServeur] = useState<string | null>(null);
  const [envoiEnCours, setEnvoiEnCours] = useState(false);
  const [messageRenvoi, setMessageRenvoi] = useState<string | null>(null);
  // Datenschutzhinweis (ajouté le 2026-09-21) : la case à cocher `consentement_rgpd` reste le
  // seul mécanisme d'acceptation (obligatoire côté backend) — cette modale porte le texte réel
  // que l'utilisateur accepte, voir DatenschutzhinweisModal.
  const [datenschutzOuvert, setDatenschutzOuvert] = useState(false);

  const {
    register,
    handleSubmit,
    setValue,
    formState: { errors },
  } = useForm<FormValues>({
    resolver: zodResolver(registerSchema),
    defaultValues: {
      prenom: "",
      nom: "",
      date_naissance: "",
      sexe: "non_renseigne",
      cin: "",
      passeport: "",
      email: "",
      telephone: "",
      adresse_de: "",
      code_postal_de: "",
      ville_de: "",
      land_de: "",
      ville_origine_tn: "",
      gouvernorat_tn: "",
      password: "",
      confirmPassword: "",
      langue_preferee: "fr",
      // La case démarre décochée (false) ; le type littéral `true` du schéma
      // Zod ne l'autorise qu'après coche — cast nécessaire pour la valeur
      // par défaut réelle du champ non contrôlé.
      consentement_rgpd: false as unknown as true,
      volljaehrig: false as unknown as true,
    },
  });

  useEffect(() => {
    const e = einladung.data;
    if (!e) return;
    setValue("email", e.email);
    setValue("prenom", e.vorname);
    setValue("nom", e.nachname);
  }, [einladung.data, setValue]);

  const {
    register: registerCode,
    handleSubmit: handleSubmitCode,
    formState: { errors: erreursCode },
  } = useForm<CodeValues>({ resolver: zodResolver(codeSchema), defaultValues: { code: "" } });

  async function onSubmit(values: FormValues) {
    setErreurServeur(null);
    setEnvoiEnCours(true);
    try {
      const eingabe = {
        email: values.email,
        password: values.password,
        langue_preferee: values.langue_preferee,
        consentement_rgpd: true as const,
        volljaehrig: true as const,
        prenom: values.prenom,
        nom: values.nom,
        date_naissance: values.date_naissance,
        sexe: values.sexe,
        cin: values.cin || undefined,
        passeport: values.passeport || undefined,
        telephone: values.telephone,
        adresse_de: values.adresse_de,
        code_postal_de: values.code_postal_de || undefined,
        ville_de: values.ville_de,
        land_de: values.land_de || undefined,
        ville_origine_tn: values.ville_origine_tn || undefined,
        gouvernorat_tn: values.gouvernorat_tn || undefined,
        einladung_token: einladungToken || undefined,
      };
      await mitPruefung((extra) => registerCompte({ ...eingabe, ...extra }));
      setEmailInscrit(values.email);
      setStep("confirm");
    } catch (error) {
      setErreurServeur(extractApiErrorMessage(error, t("register.error_generique")));
    } finally {
      setEnvoiEnCours(false);
    }
  }

  async function onSubmitCode(values: CodeValues) {
    setErreurServeur(null);
    setEnvoiEnCours(true);
    try {
      await confirmRegistration(emailInscrit, values.code);
      setStep("success");
    } catch (error) {
      setErreurServeur(extractApiErrorMessage(error, t("register.confirm_error_code_invalide")));
    } finally {
      setEnvoiEnCours(false);
    }
  }

  async function renvoyerCode() {
    setMessageRenvoi(null);
    try {
      const { message } = await resendRegistrationCode(emailInscrit);
      setMessageRenvoi(message);
    } catch {
      setMessageRenvoi(t("register.confirm_renvoi_erreur"));
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-gradient-to-br from-sb to-ca p-4">
      <div className="w-full max-w-[560px] rounded-cid-lg bg-bg-primary p-8 shadow-2xl">
        <div className="mb-6 flex flex-col items-center gap-2.5">
          <BrandLogo className="h-[54px] w-[54px] shadow-lg shadow-ca/50" />
          <h1 className="text-center text-lg font-bold text-text-primary">{t("register.title")}</h1>
          <p className="text-center text-xs text-text-tertiary">{t("register.subtitle")}</p>
        </div>

        {step === "success" && (
          <div className="text-center">
            <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-status-successBg text-xl text-status-successText">
              ✓
            </div>
            <p className="mb-1 text-sm font-semibold text-text-primary">
              {t("register.succes_titre")}
            </p>
            <p className="mb-5 text-sm text-text-secondary">{t("register.succes_message")}</p>
            <Link
              to="/login"
              state={location.state}
              className="inline-block rounded-cid bg-ca px-4 py-2 text-sm font-semibold text-white hover:bg-cad"
            >
              {t("register.succes_retour_connexion")}
            </Link>
          </div>
        )}

        {step === "confirm" && (
          <form
            onSubmit={handleSubmitCode(onSubmitCode)}
            className="flex flex-col gap-3 text-center"
          >
            <p className="text-sm text-text-secondary">
              {t("register.confirm_message", { email: emailInscrit })}
            </p>
            <input
              type="text"
              inputMode="numeric"
              maxLength={6}
              aria-label={t("register.confirm_code")}
              {...registerCode("code")}
              className="mx-auto w-full max-w-[200px] rounded-cid border border-text-tertiary/20 px-3 py-2 text-center text-lg tracking-[0.4em] outline-none focus:border-ca"
              placeholder="000000"
            />
            {erreursCode.code && (
              <span className="text-xs text-status-dangerText">
                {t("register.confirm_error_format")}
              </span>
            )}
            {erreurServeur && <p className="text-sm text-status-dangerText">{erreurServeur}</p>}
            <button
              type="submit"
              disabled={envoiEnCours}
              className="mt-1 rounded-cid bg-ca py-2.5 text-sm font-semibold text-white transition hover:bg-cad disabled:opacity-60"
            >
              {envoiEnCours ? t("register.loading") : t("register.confirm_submit")}
            </button>
            <button type="button" onClick={renvoyerCode} className="text-xs text-ca underline">
              {t("register.confirm_renvoyer")}
            </button>
            {messageRenvoi && <p className="text-xs text-text-tertiary">{messageRenvoi}</p>}
          </form>
        )}

        {step === "form" && (
          <form onSubmit={handleSubmit(onSubmit)} className="flex flex-col gap-5">
            <MenschFalle feld={falle} />
            <section>
              <h2 className="mb-2 text-xs font-semibold uppercase text-text-tertiary">
                {t("register.section_personnelles")}
              </h2>
              <div className="grid gap-3 sm:grid-cols-2">
                <Champ
                  label={t("register.prenom")}
                  htmlFor="prenom"
                  requis
                  erreur={errors.prenom && t("register.error_champ_requis")}
                >
                  <input
                    id="prenom"
                    autoComplete="given-name"
                    {...register("prenom")}
                    className={champClasses}
                  />
                </Champ>
                <Champ
                  label={t("register.nom")}
                  htmlFor="nom"
                  requis
                  erreur={errors.nom && t("register.error_champ_requis")}
                >
                  <input
                    id="nom"
                    autoComplete="family-name"
                    {...register("nom")}
                    className={champClasses}
                  />
                </Champ>
                <Champ
                  label={t("register.date_naissance")}
                  htmlFor="date_naissance"
                  requis
                  erreur={
                    errors.date_naissance &&
                    t(
                      errors.date_naissance.message === "unter_18"
                        ? "alter.registrierung_unter_18"
                        : "register.error_champ_requis",
                    )
                  }
                >
                  <input
                    id="date_naissance"
                    autoComplete="bday"
                    type="date"
                    {...register("date_naissance")}
                    className={champClasses}
                  />
                </Champ>
                <Champ label={t("register.sexe")} htmlFor="sexe">
                  <select id="sexe" {...register("sexe")} className={champClasses}>
                    <option value="non_renseigne">{t("register.sexe_non_renseigne")}</option>
                    <option value="homme">{t("register.sexe_homme")}</option>
                    <option value="femme">{t("register.sexe_femme")}</option>
                  </select>
                </Champ>
                <Champ
                  label={t("register.cin")}
                  htmlFor="cin"
                  erreur={
                    errors.cin &&
                    (errors.cin.message === "cin_ou_passeport_requis"
                      ? t("register.error_cin_ou_passeport_requis")
                      : t("register.error_champ_requis"))
                  }
                >
                  <input
                    id="cin"
                    autoComplete="off"
                    {...register("cin")}
                    className={champClasses}
                  />
                </Champ>
                <Champ label={t("register.passeport")} htmlFor="passeport">
                  <input
                    id="passeport"
                    autoComplete="off"
                    {...register("passeport")}
                    className={champClasses}
                  />
                </Champ>
              </div>
              <p className="mt-1 text-xs text-text-tertiary">
                {t("register.aide_cin_ou_passeport")}
              </p>
            </section>

            <section>
              <h2 className="mb-2 text-xs font-semibold uppercase text-text-tertiary">
                {t("register.section_contact")}
              </h2>
              <div className="grid gap-3 sm:grid-cols-2">
                <Champ
                  label={t("register.email")}
                  htmlFor="email"
                  requis
                  erreur={errors.email && t("register.error_generique")}
                >
                  <input
                    id="email"
                    autoComplete="email"
                    type="email"
                    readOnly={Boolean(einladung.data)}
                    {...register("email")}
                    className={champClasses}
                  />
                </Champ>
                <Champ
                  label={t("register.telephone")}
                  htmlFor="telephone"
                  requis
                  erreur={errors.telephone && t("register.error_champ_requis")}
                >
                  <input
                    id="telephone"
                    autoComplete="tel"
                    {...register("telephone")}
                    className={champClasses}
                  />
                </Champ>
              </div>
            </section>

            <section>
              <h2 className="mb-2 text-xs font-semibold uppercase text-text-tertiary">
                {t("register.section_adresse")}
              </h2>
              <div className="grid gap-3 sm:grid-cols-2">
                <Champ
                  label={t("register.adresse_de")}
                  htmlFor="adresse_de"
                  requis
                  erreur={errors.adresse_de && t("register.error_champ_requis")}
                >
                  <input
                    id="adresse_de"
                    autoComplete="street-address"
                    {...register("adresse_de")}
                    className={champClasses}
                  />
                </Champ>
                <Champ label={t("register.code_postal_de")} htmlFor="code_postal_de">
                  <input
                    id="code_postal_de"
                    autoComplete="postal-code"
                    {...register("code_postal_de")}
                    className={champClasses}
                  />
                </Champ>
                <Champ
                  label={t("register.ville_de")}
                  htmlFor="ville_de"
                  requis
                  erreur={errors.ville_de && t("register.error_champ_requis")}
                >
                  <input
                    id="ville_de"
                    autoComplete="address-level2"
                    {...register("ville_de")}
                    className={champClasses}
                  />
                </Champ>
                <Champ label={t("register.land_de")} htmlFor="land_de">
                  <select id="land_de" {...register("land_de")} className={champClasses}>
                    <option value="">—</option>
                    {BUNDESLANDER.map((l) => (
                      <option key={l.value} value={l.value}>
                        {l.label}
                      </option>
                    ))}
                  </select>
                </Champ>
                <Champ label={t("register.ville_origine_tn")} htmlFor="ville_origine_tn">
                  <input
                    id="ville_origine_tn"
                    autoComplete="off"
                    {...register("ville_origine_tn")}
                    className={champClasses}
                  />
                </Champ>
                <Champ label={t("register.gouvernorat_tn")} htmlFor="gouvernorat_tn">
                  <input
                    id="gouvernorat_tn"
                    autoComplete="off"
                    {...register("gouvernorat_tn")}
                    className={champClasses}
                  />
                </Champ>
              </div>
            </section>

            <section>
              <h2 className="mb-2 text-xs font-semibold uppercase text-text-tertiary">
                {t("register.section_securite")}
              </h2>
              <div className="grid gap-3 sm:grid-cols-2">
                <Champ
                  label={t("register.password")}
                  htmlFor="password"
                  requis
                  erreur={errors.password && t("register.error_password_min")}
                >
                  <input
                    id="password"
                    autoComplete="new-password"
                    type="password"
                    {...register("password")}
                    className={champClasses}
                  />
                </Champ>
                <Champ
                  label={t("register.confirm_password")}
                  htmlFor="confirmPassword"
                  requis
                  erreur={errors.confirmPassword && t("register.error_password_mismatch")}
                >
                  <input
                    id="confirmPassword"
                    autoComplete="new-password"
                    type="password"
                    {...register("confirmPassword")}
                    className={champClasses}
                  />
                </Champ>
                <Champ label={t("register.langue_preferee")} htmlFor="langue_preferee">
                  <select
                    id="langue_preferee"
                    {...register("langue_preferee")}
                    className={champClasses}
                  >
                    <option value="fr">Français</option>
                    <option value="de">Deutsch</option>
                    <option value="ar">العربية</option>
                  </select>
                </Champ>
              </div>

              {/* Le lien reste HORS du <label> ci-dessous à dessein : un texte supplémentaire
                  à l'intérieur du <label> changerait le nom accessible de la case à cocher
                  (voir RegisterPage.test.tsx, getByLabelText("register.consentement_rgpd")). */}
              <button
                type="button"
                onClick={() => setDatenschutzOuvert(true)}
                className="mt-3 text-left text-xs font-medium text-ca underline underline-offset-2"
              >
                {t("register.lire_datenschutzhinweis")}
              </button>
              <p className="mt-2 text-xs text-text-secondary">{t("register.foto_hinweis")}</p>
              <label className="mt-2 flex items-start gap-2 text-xs text-text-secondary">
                <input type="checkbox" className="mt-0.5 accent-ca" {...register("volljaehrig")} />
                {t("alter.bestaetigung")}
              </label>
              {errors.volljaehrig && (
                <span className="mt-1 block text-xs text-status-dangerText">
                  {t("alter.bestaetigung_fehlt")}
                </span>
              )}
              <label className="mt-2 flex items-start gap-2 text-xs text-text-secondary">
                <input
                  type="checkbox"
                  className="mt-0.5 accent-ca"
                  {...register("consentement_rgpd")}
                />
                {t("register.consentement_rgpd")}
              </label>
              {errors.consentement_rgpd && (
                <span className="mt-1 block text-xs text-status-dangerText">
                  {t("register.error_rgpd_requis")}
                </span>
              )}
            </section>

            {erreurServeur && <p className="text-sm text-status-dangerText">{erreurServeur}</p>}

            <button
              type="submit"
              disabled={envoiEnCours}
              className="rounded-cid bg-ca py-2.5 text-sm font-semibold text-white transition hover:bg-cad disabled:opacity-60"
            >
              {envoiEnCours ? t("register.loading") : t("register.submit")}
            </button>

            <p className="text-center text-xs text-text-tertiary">
              {t("register.deja_membre")}{" "}
              <Link
                to="/login"
                state={location.state}
                className="font-medium text-ca hover:underline"
              >
                {t("register.se_connecter")}
              </Link>
            </p>
          </form>
        )}
      </div>
      {datenschutzOuvert && <DatenschutzhinweisModal onClose={() => setDatenschutzOuvert(false)} />}
    </div>
  );
}

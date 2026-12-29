/**
 * Page de connexion — étape 1 (email/mdp) + étape 2 conditionnelle (2FA),
 * cf mockup #sc-login et FDD §3.1 / §5.1. Design : dégradé sb -> ca.
 *
 * Redirection post-connexion (retour utilisateur du 2026-09-27, voir docstring RequireAuth.tsx) :
 * si l'utilisateur a été renvoyé ici depuis une page protégée (typiquement /mon-adhesion via le
 * CTA "Mitglied werden" du hero), `location.state.from` porte cette page — on y retourne après
 * connexion plutôt que vers /dashboard en dur. Le lien "Créer un compte" relaie ce même state
 * vers /register, pour que le même retour fonctionne après une inscription (voir RegisterPage.tsx).
 */
import { useState } from "react";
import { isAxiosError } from "axios";
import { useTranslation } from "react-i18next";
import { Link, useLocation, useNavigate } from "react-router-dom";
import type { Location } from "react-router-dom";

import { login, loginMitPasskey, verify2FA, sendOtp } from "../api/auth";
import BrandLogo from "../components/ui/BrandLogo";
import { setRememberMe, useAuthStore } from "../store/authStore";
import { extractApiErrorMessage } from "../utils/apiError";
import { istAbbruch, passkeysUnterstuetzt } from "../utils/webauthn";

type Step = "credentials" | "twofa";

// Codes aus apps.accounts.services.inaktiv_hinweis und der IP-Sperre.
const HINWEISE = ["konto_gesperrt", "ip_gesperrt", "email_nicht_bestaetigt", "account_inactive"];

interface LocationState {
  from?: Location;
}

export default function LoginPage() {
  const { t } = useTranslation("auth");
  const navigate = useNavigate();
  const location = useLocation();
  const loginSuccess = useAuthStore((s) => s.loginSuccess);
  // Auch die Suchparameter bleiben erhalten (z. B. `?aktion=<id>` einer geteilten Beitragsaktion).
  const zielSeite = (location.state as LocationState | null)?.from;
  const destination = zielSeite?.pathname ? `${zielSeite.pathname}${zielSeite.search ?? ""}` : "/";

  const [step, setStep] = useState<Step>("credentials");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [rememberMe, setRememberMeChecked] = useState(true);
  const [code, setCode] = useState("");
  const [loginTicket, setLoginTicket] = useState<string | null>(null);
  const [totpAvailable, setTotpAvailable] = useState(false);
  const [method, setMethod] = useState<"totp" | "email_otp">("email_otp");
  const [error, setError] = useState<string | null>(null);
  const [unbestaetigt, setUnbestaetigt] = useState(false);
  const [loading, setLoading] = useState(false);

  /** Konto gesperrt, deaktiviert oder E-Mail noch nicht bestätigt : in der Sprache der Seite. */
  function fehlerText(err: unknown, rueckfall: string) {
    const code = isAxiosError<{ code?: string }>(err) ? err.response?.data?.code : undefined;
    setUnbestaetigt(code === "email_nicht_bestaetigt");
    if (code && HINWEISE.includes(code)) return t(`login.hinweis.${code}`);
    return extractApiErrorMessage(err, rueckfall);
  }

  async function handleCredentialsSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      // Doit être appelé avant tout loginSuccess() (ici ou après l'étape 2FA
      // éventuelle) — détermine où le store persistant va écrire.
      setRememberMe(rememberMe);
      const res = await login(email, password);
      if (res.requires_2fa && res.login_ticket) {
        setLoginTicket(res.login_ticket);
        setTotpAvailable(Boolean(res.totp_available));
        setMethod(res.totp_available ? "totp" : "email_otp");
        if (!res.totp_available) {
          await sendOtp(res.login_ticket);
        }
        setStep("twofa");
      } else if (res.access && res.refresh && res.user) {
        loginSuccess(res.access, res.refresh, res.user);
        navigate(destination, { replace: true });
      }
    } catch (err) {
      setError(fehlerText(err, t("login.error_invalid")));
    } finally {
      setLoading(false);
    }
  }

  async function handlePasskey() {
    setError(null);
    setLoading(true);
    try {
      setRememberMe(rememberMe);
      const res = await loginMitPasskey();
      if (res.access && res.refresh && res.user) {
        loginSuccess(res.access, res.refresh, res.user);
        navigate(destination, { replace: true });
      }
    } catch (err) {
      // Abbruch im Geräte-Dialog ist kein Fehler.
      if (!istAbbruch(err)) setError(fehlerText(err, t("login.passkey_fehler")));
    } finally {
      setLoading(false);
    }
  }

  async function handleVerify(e: React.FormEvent) {
    e.preventDefault();
    if (!loginTicket) return;
    setError(null);
    setLoading(true);
    try {
      const res = await verify2FA(loginTicket, method, code);
      if (res.access && res.refresh && res.user) {
        loginSuccess(res.access, res.refresh, res.user);
        navigate(destination, { replace: true });
      }
    } catch {
      setError(t("twofa.error_invalid"));
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-gradient-to-br from-sb to-ca p-4">
      <div className="w-full max-w-[360px] rounded-cid-lg bg-bg-primary p-8 shadow-2xl">
        <div className="mb-6 flex flex-col items-center gap-2.5">
          <BrandLogo className="h-[54px] w-[54px] shadow-lg shadow-ca/50" />
          <h1 className="text-center text-lg font-bold text-text-primary">
            Clubistes in Deutschland
          </h1>
        </div>

        <p className="mb-4 rounded-cid border border-amber-300 bg-amber-50 px-3 py-2 text-center text-xs font-medium text-amber-800">
          {t("notice.under_construction")}
        </p>

        {step === "credentials" ? (
          <form onSubmit={handleCredentialsSubmit} className="flex flex-col gap-3">
            <label className="text-sm font-medium text-text-secondary">
              {t("login.email")}
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="mt-1 w-full rounded-cid border border-text-tertiary/20 px-3 py-2 text-sm outline-none focus:border-ca"
              />
            </label>
            <label className="text-sm font-medium text-text-secondary">
              {t("login.password")}
              <input
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="mt-1 w-full rounded-cid border border-text-tertiary/20 px-3 py-2 text-sm outline-none focus:border-ca"
              />
            </label>
            <div className="-mt-1 flex items-center justify-between">
              <label className="flex items-center gap-1.5 text-xs text-text-secondary">
                <input
                  type="checkbox"
                  className="accent-ca"
                  checked={rememberMe}
                  onChange={(e) => setRememberMeChecked(e.target.checked)}
                />
                {t("login.rester_connecte")}
              </label>
              <Link to="/forgot-password" className="text-xs text-ca hover:underline">
                {t("login.mot_de_passe_oublie")}
              </Link>
            </div>
            {error && <p className="text-sm text-status-dangerText">{error}</p>}
            {unbestaetigt && (
              <Link
                to="/register"
                state={{ from: zielSeite, bestaetigen: email }}
                className="text-sm font-medium text-ca hover:underline"
              >
                {t("login.code_eingeben")}
              </Link>
            )}
            <button
              type="submit"
              disabled={loading}
              className="mt-2 rounded-cid bg-ca py-2.5 text-sm font-semibold text-white transition hover:bg-cad disabled:opacity-60"
            >
              {loading ? t("login.loading") : t("login.submit")}
            </button>
            {passkeysUnterstuetzt() && (
              <>
                <div className="flex items-center gap-2 text-xs text-text-tertiary">
                  <span className="h-px flex-1 bg-text-tertiary/20" />
                  {t("login.oder")}
                  <span className="h-px flex-1 bg-text-tertiary/20" />
                </div>
                <button
                  type="button"
                  disabled={loading}
                  onClick={() => void handlePasskey()}
                  className="rounded-cid border border-ca py-2.5 text-sm font-semibold text-ca transition hover:bg-ca/10 disabled:opacity-60"
                >
                  {t("login.passkey")}
                </button>
              </>
            )}
            <p className="text-center text-xs text-text-tertiary">
              {t("register.pas_de_compte")}{" "}
              <Link
                to="/register"
                state={location.state}
                className="font-medium text-ca hover:underline"
              >
                {t("register.creer_compte")}
              </Link>
              {" · "}
              <Link to="/fan" className="font-medium text-ca hover:underline">
                {t("fan.link_login")}
              </Link>
            </p>
          </form>
        ) : (
          <form onSubmit={handleVerify} className="flex flex-col gap-3">
            <p className="text-sm text-text-secondary">
              {method === "totp" ? t("twofa.enter_code_totp") : t("twofa.enter_code_email")}
            </p>
            <input
              type="text"
              inputMode="numeric"
              maxLength={6}
              required
              value={code}
              onChange={(e) => setCode(e.target.value)}
              className="mt-1 w-full rounded-cid border border-text-tertiary/20 px-3 py-2 text-center text-lg tracking-[0.4em] outline-none focus:border-ca"
              placeholder="000000"
            />
            {totpAvailable && (
              <button
                type="button"
                className="text-xs text-ca underline"
                onClick={async () => {
                  setMethod(method === "totp" ? "email_otp" : "totp");
                  if (method === "totp" && loginTicket) await sendOtp(loginTicket);
                }}
              >
                {method === "totp" ? t("twofa.use_email_instead") : t("twofa.use_totp_instead")}
              </button>
            )}
            {error && <p className="text-sm text-status-dangerText">{error}</p>}
            <button
              type="submit"
              disabled={loading}
              className="mt-2 rounded-cid bg-ca py-2.5 text-sm font-semibold text-white transition hover:bg-cad disabled:opacity-60"
            >
              {loading ? t("login.loading") : t("twofa.submit")}
            </button>
          </form>
        )}
      </div>
    </div>
  );
}

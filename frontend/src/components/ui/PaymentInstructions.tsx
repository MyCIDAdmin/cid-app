/**
 * Zahlungsanweisungen ohne Online-Bezahlung (SEPA-Überweisung, PayPal). Die Angaben kommen seit dem
 * 28.12.2026 aus der App-Einstellung „Zahlungsverbindungen“ (vorher fest im Code) ; der
 * Finanzdirektor bestätigt den Eingang weiterhin von Hand.
 */
import { useTranslation } from "react-i18next";

import { useZahlungsdaten } from "../../hooks/useZahlungshinweise";

interface PaymentInstructionsProps {
  mode: "virement_sepa" | "paypal";
  /** Fester Verwendungszweck, damit der Eingang zugeordnet werden kann. */
  referenz?: string;
  className?: string;
}

export default function PaymentInstructions({
  mode,
  referenz,
  className = "",
}: PaymentInstructionsProps) {
  const { t, i18n } = useTranslation("common");
  const { data, isLoading, isError } = useZahlungsdaten();
  const sepa = mode === "virement_sepa";
  const wert = sepa ? data?.iban : data?.paypal_email;
  const qr = sepa ? data?.qr_bank_url : data?.qr_paypal_url;
  // Kein PayPal hinterlegt : nichts anzeigen. Eine fehlende IBAN dagegen offen sagen.
  if (data && !wert && !qr && !sepa) return null;
  const hinweis = i18n.language?.startsWith("fr")
    ? data?.paypal_hinweis_fr
    : data?.paypal_hinweis_de;

  return (
    <div
      className={`rounded-cid border border-text-tertiary/20 bg-bg-tertiary/40 p-3 text-xs ${className}`}
    >
      <div className="mb-1 font-semibold text-text-primary">
        {t(sepa ? "paiement_instructions.virement_titre" : "paiement_instructions.paypal_titre")}
      </div>
      {isLoading && <div className="text-text-tertiary">{t("paiement_instructions.laedt")}</div>}
      {(isError || (data && !wert && !qr)) && (
        <div className="text-status-dangerText">{t("paiement_instructions.fehlt")}</div>
      )}
      {data && wert && (
        <>
          {sepa && <div className="text-text-secondary">{data.kontoinhaber}</div>}
          <div className="break-words font-mono text-sm text-text-primary">{wert}</div>
          {sepa && (data.bic || data.bank) && (
            <div className="text-text-secondary">
              {[data.bic && `BIC ${data.bic}`, data.bank].filter(Boolean).join(" · ")}
            </div>
          )}
          {referenz && (
            <div className="mt-1 text-text-secondary">
              {t("paiement_instructions.referenz")}{" "}
              <span className="font-mono text-sm text-text-primary">{referenz}</span>
            </div>
          )}
          {!sepa && hinweis && <div className="mt-1 text-status-warningText">{hinweis}</div>}
        </>
      )}
      {qr && (
        <div className="mt-3 flex flex-col items-center gap-2 text-center">
          {/* Heller Rand : dunkler Modus und transparente Bilder bleiben scanbar. */}
          <img
            data-speichern-erlaubt
            src={qr}
            alt={t(sepa ? "paiement_instructions.qr_bank" : "paiement_instructions.qr_paypal")}
            className="h-40 w-40 rounded-cid bg-white object-contain p-2"
          />
          <span className="max-w-[18rem] text-text-secondary">
            {t(
              sepa ? "paiement_instructions.qr_bank_text" : "paiement_instructions.qr_paypal_text",
            )}
          </span>
        </div>
      )}
    </div>
  );
}

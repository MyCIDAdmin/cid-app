/**
 * „Foto entfernen lassen“ (Wunsch Ghazi, 2027-01-01) : wer auf einem Bild zu sehen ist, beauftragt
 * die Löschung per Ticket. Ohne Anmeldung gibt es keine Tickets, dann öffnet sich eine E-Mail.
 */
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import { useAuthStore } from "../../store/authStore";
import { VEREINS_EMAIL } from "../../utils/kontakt";

interface Props {
  /** Pfad zum Bild in der App ; steht im Ticket, damit das Büro es sofort findet. */
  pfad?: string;
  className?: string;
}

export default function FotoEntfernenKnopf({ pfad, className = "" }: Props) {
  const { t } = useTranslation("common");
  const angemeldet = useAuthStore((s) => s.isAuthenticated);
  const klasse = `inline-block rounded-full border border-current px-2.5 py-0.5 font-medium hover:opacity-80 ${className}`;
  const link = pfad ? `${window.location.origin}${pfad}` : "";

  if (angemeldet)
    return (
      <Link to="/support?neu=foto" state={{ fotoLink: link }} className={klasse}>
        {t("foto_entfernen.knopf")}
      </Link>
    );
  const betreff = encodeURIComponent(t("foto_entfernen.betreff"));
  const text = encodeURIComponent(t("foto_entfernen.text_email", { link }));
  return (
    <a href={`mailto:${VEREINS_EMAIL}?subject=${betreff}&body=${text}`} className={klasse}>
      {t("foto_entfernen.knopf_email", { email: VEREINS_EMAIL })}
    </a>
  );
}

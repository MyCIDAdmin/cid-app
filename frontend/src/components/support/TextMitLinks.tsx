/** Text mit anklickbaren Links : Adressen der App öffnen direkt in der App, andere in neuem Tab. */
import { Link } from "react-router-dom";

const ADRESSE = /(https?:\/\/[^\s<>"]+)/g;
const ohneWww = (host: string) => host.replace(/^www\./, "");

export default function TextMitLinks({ text }: { text: string }) {
  return (
    <>
      {text.split(ADRESSE).map((teil, i) => {
        if (i % 2 === 0) return teil;
        // Satzzeichen am Ende gehören nicht zur Adresse.
        const rest = teil.match(/[.,;:!?)]+$/)?.[0] ?? "";
        const adresse = rest ? teil.slice(0, -rest.length) : teil;
        let url: URL;
        try {
          url = new URL(adresse);
        } catch {
          return teil;
        }
        const klasse = "break-all font-medium text-ca underline underline-offset-2";
        return (
          <span key={i}>
            {ohneWww(url.host) === ohneWww(window.location.host) ? (
              <Link to={`${url.pathname}${url.search}${url.hash}`} className={klasse}>
                {adresse}
              </Link>
            ) : (
              <a href={adresse} target="_blank" rel="noopener noreferrer" className={klasse}>
                {adresse}
              </a>
            )}
            {rest}
          </span>
        );
      })}
    </>
  );
}

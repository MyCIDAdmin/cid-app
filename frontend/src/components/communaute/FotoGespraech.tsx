/**
 * Unter dem groß geöffneten Foto : wem es gefällt, alle Kommentare und das Kommentarfeld (Wunsch
 * Ghazi, 2027-01-01). Die Verwaltung der Fotoalben kann Kommentare und das Foto hier löschen.
 */
import { useState } from "react";
import { useTranslation } from "react-i18next";

import {
  useCommenterPhoto,
  useLikerPhoto,
  useLoeschePhotoKommentar,
  useSupprimerPhoto,
  useVerpixelePhoto,
} from "../../hooks/useCommunaute";
import type { Photo } from "../../types/communaute";
import { lokaleSprache } from "../../utils/datum";
import VerpixelnDialog from "./VerpixelnDialog";

export default function FotoGespraech({
  photo,
  darfVerwalten,
  onGeloescht,
}: {
  photo: Photo;
  darfVerwalten: boolean;
  onGeloescht: () => void;
}) {
  const { t } = useTranslation("communaute");
  const liker = useLikerPhoto();
  const kommentieren = useCommenterPhoto();
  const kommentarWeg = useLoeschePhotoKommentar();
  const fotoWeg = useSupprimerPhoto();
  const [text, setText] = useState("");
  const [sicher, setSicher] = useState(false);
  const verpixeln = useVerpixelePhoto();
  const [rahmenOffen, setRahmenOffen] = useState(false);
  const namen = photo.gefaellt ?? [];
  const fehler = liker.isError || kommentieren.isError || kommentarWeg.isError || fotoWeg.isError;

  return (
    <section
      aria-label={t("foto_gespraech.titel")}
      className="mt-3 w-full max-w-lg rounded-cid-lg bg-bg-primary p-3 text-left text-sm text-text-primary"
    >
      <div className="flex items-start gap-2">
        <button
          type="button"
          aria-pressed={photo.jaime}
          aria-label={t("foto_gespraech.gefaellt_mir")}
          onClick={() => liker.mutate(photo.id)}
          className={`flex-none ${photo.jaime ? "font-bold text-ca" : "text-text-tertiary"}`}
        >
          ♥ {photo.nombre_likes}
        </button>
        <p className="min-w-0 text-text-secondary">
          {namen.length > 0
            ? t("foto_gespraech.gefaellt", { namen: namen.join(", ") })
            : t("foto_gespraech.gefaellt_niemand")}
        </p>
      </div>

      <h3 className="mt-3 text-xs font-semibold text-text-tertiary">
        {t("foto_gespraech.kommentare", { count: photo.commentaires.length })}
      </h3>
      {photo.commentaires.length === 0 ? (
        <p className="mt-1 text-xs text-text-tertiary">{t("foto_gespraech.keine")}</p>
      ) : (
        <ul className="mt-1 flex flex-col gap-2">
          {photo.commentaires.map((k) => (
            <li key={k.id} className="flex items-start gap-2">
              <div className="min-w-0 flex-1">
                <p className="break-words">
                  <span className="font-semibold">
                    {k.auteur.prenom} {k.auteur.nom}
                  </span>{" "}
                  {k.contenu}
                </p>
                <p className="text-[11px] text-text-tertiary">
                  {new Date(k.created_at).toLocaleString(lokaleSprache(), {
                    dateStyle: "short",
                    timeStyle: "short",
                  })}
                </p>
              </div>
              {k.darf_loeschen && (
                <button
                  type="button"
                  onClick={() => kommentarWeg.mutate(k.id)}
                  className="flex-none text-xs text-status-dangerText hover:underline"
                >
                  {t("albums.supprimer")}
                </button>
              )}
            </li>
          ))}
        </ul>
      )}

      <form
        className="mt-3 flex gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          if (!text.trim()) return;
          kommentieren.mutate(
            { photoId: photo.id, contenu: text.trim() },
            { onSuccess: () => setText("") },
          );
        }}
      >
        <input
          type="text"
          value={text}
          onChange={(e) => setText(e.target.value)}
          aria-label={t("albums.placeholder_commentaire")}
          placeholder={t("albums.placeholder_commentaire")}
          className="min-w-0 flex-1 rounded-cid border border-text-tertiary/30 bg-bg-primary px-2 py-1.5 text-sm"
        />
        <button
          type="submit"
          disabled={!text.trim() || kommentieren.isPending}
          className="rounded-cid bg-ca px-3 py-1.5 text-xs font-medium text-white hover:bg-cad disabled:opacity-50"
        >
          {t("albums.envoyer")}
        </button>
      </form>
      {fehler && (
        <p role="alert" className="mt-2 text-xs text-status-dangerText">
          {t("foto_gespraech.fehler")}
        </p>
      )}

      {(darfVerwalten || photo.est_proprietaire) && (
        <div className="mt-3 flex flex-wrap items-center gap-3 border-t border-text-tertiary/15 pt-2 text-xs">
          {sicher ? (
            <>
              <span>{t("foto_gespraech.sicher")}</span>
              <button
                type="button"
                disabled={fotoWeg.isPending}
                onClick={() => fotoWeg.mutate(photo.id, { onSuccess: onGeloescht })}
                className="font-semibold text-status-dangerText hover:underline"
              >
                {t("foto_gespraech.ja")}
              </button>
              <button type="button" onClick={() => setSicher(false)} className="hover:underline">
                {t("foto_gespraech.nein")}
              </button>
            </>
          ) : (
            <>
              {darfVerwalten && (
                <button
                  type="button"
                  onClick={() => setRahmenOffen(true)}
                  className="font-semibold text-ca hover:underline"
                >
                  {t("verpixeln.knopf")}
                </button>
              )}
              <button
                type="button"
                onClick={() => setSicher(true)}
                className="font-semibold text-status-dangerText hover:underline"
              >
                {t("foto_gespraech.foto_loeschen")}
              </button>
            </>
          )}
        </div>
      )}
      {rahmenOffen && (
        <VerpixelnDialog
          src={photo.image}
          laeuft={verpixeln.isPending}
          fehler={verpixeln.isError}
          onClose={() => setRahmenOffen(false)}
          onSpeichern={(bereiche) =>
            verpixeln.mutate({ id: photo.id, bereiche }, { onSuccess: () => setRahmenOffen(false) })
          }
        />
      )}
    </section>
  );
}

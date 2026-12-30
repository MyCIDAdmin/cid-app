import { IconUser, IconUserPlus } from "@tabler/icons-react";

import { initialen } from "../../utils/organigramm";

interface Props {
  name?: string;
  foto?: string | null;
  frei?: boolean;
  gross?: boolean;
}

/** Rundes Bild ; ohne Bild die Initialen, ohne Namen ein Symbol. Rein dekorativ (Name steht daneben). */
export default function PersonBild({ name, foto, frei = false, gross = false }: Props) {
  const groesse = gross ? "h-24 w-24 text-2xl" : "h-12 w-12 text-sm";
  if (foto) {
    return <img src={foto} alt="" className={`${groesse} shrink-0 rounded-full object-cover`} />;
  }
  const Symbol = frei ? IconUserPlus : IconUser;
  return (
    <span
      aria-hidden="true"
      className={`${groesse} flex shrink-0 items-center justify-center rounded-full font-semibold ${
        frei
          ? "border-2 border-dashed border-ca text-ca"
          : name
            ? "bg-ca text-white"
            : "bg-bg-tertiary text-text-tertiary"
      }`}
    >
      {name ? initialen(name) : <Symbol size={gross ? 40 : 22} />}
    </span>
  );
}

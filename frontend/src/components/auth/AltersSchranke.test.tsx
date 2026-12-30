import { fireEvent, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import * as alterApi from "../../api/alter";
import * as authApi from "../../api/auth";
import { type CidUser, useAuthStore } from "../../store/authStore";
import { renderWithProviders } from "../../test/renderWithProviders";
import { alterInJahren, istVolljaehrig } from "../../utils/alter";
import AltersSchranke from "./AltersSchranke";

vi.mock("../../api/alter");
vi.mock("../../api/auth");

const konto = (alter_status: CidUser["alter_status"]) =>
  ({ id: "u1", email: "a@b.de", role: "membre", langue_preferee: "de", alter_status }) as CidUser;
const zeigen = (route = "/dashboard") =>
  renderWithProviders(<AltersSchranke>Inhalt</AltersSchranke>, { route, path: route });

beforeEach(() => vi.resetAllMocks());

describe("Alter berechnen", () => {
  const heute = new Date(2026, 11, 30);
  it("zählt volle Jahre", () => {
    expect(alterInJahren("2008-12-30", heute)).toBe(18);
    expect(alterInJahren("2008-12-31", heute)).toBe(17);
    expect(alterInJahren("2027-01-01", heute)).toBeNull();
    expect(alterInJahren("")).toBeNull();
  });
  it("kennt die Grenze", () => {
    expect(istVolljaehrig("1990-01-01")).toBe(true);
    expect(istVolljaehrig(`${new Date().getFullYear() - 10}-01-01`)).toBe(false);
  });
});

describe("AltersSchranke", () => {
  it("lässt Volljährige und rechtliche Seiten durch", () => {
    useAuthStore.setState({ user: konto("ok"), isAuthenticated: true });
    zeigen();
    expect(screen.getByText("Inhalt")).toBeInTheDocument();
  });

  it("zeigt die Datenschutzseite auch ohne Zugang", () => {
    useAuthStore.setState({ user: konto("unter_18"), isAuthenticated: true });
    zeigen("/datenschutz");
    expect(screen.getByText("Inhalt")).toBeInTheDocument();
  });

  it("fragt ein fehlendes Datum ab und warnt vor der Sperre", async () => {
    useAuthStore.setState({ user: konto("fehlt"), isAuthenticated: true });
    vi.mocked(alterApi.gebeGeburtsdatumAn).mockResolvedValue({ status: "ok", frei_ab: null });
    vi.mocked(authApi.fetchMe).mockResolvedValue(konto("ok"));
    zeigen();
    expect(screen.queryByText("Inhalt")).toBeNull();
    const datum = screen.getByLabelText("register.date_naissance");
    fireEvent.change(datum, { target: { value: `${new Date().getFullYear() - 10}-01-01` } });
    expect(screen.getByText("alter.frage_unter_18")).toBeInTheDocument();

    fireEvent.change(datum, { target: { value: "1990-01-01" } });
    expect(screen.queryByText("alter.frage_unter_18")).toBeNull();
    expect(screen.getByText("alter.frage_senden")).toBeDisabled();
    fireEvent.click(screen.getByLabelText("alter.frage_richtig"));
    fireEvent.click(screen.getByText("alter.frage_senden"));
    await waitFor(() => expect(alterApi.gebeGeburtsdatumAn).toHaveBeenCalledWith("1990-01-01"));
    expect(await screen.findByText("Inhalt")).toBeInTheDocument();
  });

  it("öffnet sich, sobald der Server das Konto freigibt", async () => {
    useAuthStore.setState({ user: konto("unter_18"), isAuthenticated: true });
    vi.mocked(alterApi.getAlterStand).mockResolvedValue({ status: "ok", frei_ab: null });
    vi.mocked(authApi.fetchMe).mockResolvedValue(konto("ok"));
    zeigen();
    expect(screen.getByText("alter.gesperrt_titel")).toBeInTheDocument();
    expect(await screen.findByText("Inhalt")).toBeInTheDocument();
  });
});

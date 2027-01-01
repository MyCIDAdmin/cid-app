import { screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { useAuthStore } from "../../store/authStore";
import { renderWithProviders } from "../../test/renderWithProviders";
import FotoEntfernenKnopf from "./FotoEntfernenKnopf";

describe("FotoEntfernenKnopf", () => {
  afterEach(() => useAuthStore.setState({ isAuthenticated: false }));

  it("führt Angemeldete zum vorausgefüllten Ticket", () => {
    useAuthStore.setState({ isAuthenticated: true });
    renderWithProviders(<FotoEntfernenKnopf pfad="/albums/a?foto=b" />);
    expect(screen.getByRole("link")).toHaveAttribute("href", "/support?neu=foto");
  });

  it("öffnet für Besucher eine E-Mail an den Verein", () => {
    renderWithProviders(<FotoEntfernenKnopf />);
    expect(screen.getByRole("link").getAttribute("href")).toMatch(
      /^mailto:info@clubistesindeutschland\.org\?subject=/,
    );
  });
});

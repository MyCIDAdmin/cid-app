import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { renderWithProviders } from "../../test/renderWithProviders";
import TextMitLinks from "./TextMitLinks";

describe("TextMitLinks", () => {
  it("öffnet Adressen der App in der App, ohne Satzzeichen am Ende", () => {
    renderWithProviders(
      <TextMitLinks text={`Bild: ${window.location.origin}/albums/a?foto=b. Danke`} />,
    );
    const link = screen.getByRole("link");
    expect(link).toHaveAttribute("href", "/albums/a?foto=b");
    expect(link).not.toHaveAttribute("target");
  });

  it("öffnet fremde Adressen sicher in neuem Tab und lässt anderes als Text stehen", () => {
    renderWithProviders(<TextMitLinks text="https://example.org/x und javascript:alert(1)" />);
    const links = screen.getAllByRole("link");
    expect(links).toHaveLength(1);
    expect(links[0]).toHaveAttribute("rel", "noopener noreferrer");
  });
});

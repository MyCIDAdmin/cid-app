import axios from "axios";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { useAuthStore } from "../store/authStore";
import { abmelden } from "./abmelden";

describe("abmelden", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("widerruft das Refresh-Token und leert die Sitzung", () => {
    const post = vi.spyOn(axios, "post").mockResolvedValue({ data: {} });
    const logout = vi.fn();
    vi.spyOn(useAuthStore, "getState").mockReturnValue({
      refreshToken: "r-123",
      isAuthenticated: true,
      logout,
    } as unknown as ReturnType<typeof useAuthStore.getState>);
    abmelden();
    expect(post).toHaveBeenCalledWith(
      expect.stringContaining("/auth/logout/"),
      { refresh: "r-123" },
      expect.objectContaining({ withCredentials: true }),
    );
    expect(logout).toHaveBeenCalled();
  });

  it("loggt auch bei Netzwerkfehler und ohne Token lokal aus", async () => {
    const post = vi.spyOn(axios, "post").mockRejectedValue(new Error("offline"));
    const logout = vi.fn();
    const state = vi.spyOn(useAuthStore, "getState");
    state.mockReturnValue({
      refreshToken: "r",
      isAuthenticated: true,
      logout,
    } as unknown as ReturnType<typeof useAuthStore.getState>);
    abmelden();
    await Promise.resolve();
    expect(logout).toHaveBeenCalledTimes(1);
    state.mockReturnValue({
      refreshToken: null,
      isAuthenticated: false,
      logout,
    } as unknown as ReturnType<typeof useAuthStore.getState>);
    abmelden();
    expect(post).toHaveBeenCalledTimes(1);
    expect(logout).toHaveBeenCalledTimes(2);
  });
});

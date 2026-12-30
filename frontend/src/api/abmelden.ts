/**
 * Meldet ab und widerruft das Refresh-Token serverseitig (`POST /auth/logout/`), damit ein
 * abgegriffenes Token nach dem Logout nicht weiter gültig bleibt (Sicherheitsprüfung 2026-10-07).
 * Ohne Interceptor : ein abgelaufenes Zugriffstoken darf die Sitzung hier nicht erneuern.
 * Der lokale Logout geschieht immer — ein Netzwerkfehler beim Widerruf blockiert ihn nicht.
 */
import axios from "axios";

import { sitzungsKopf, useAuthStore } from "../store/authStore";
import { API_BASE_URL } from "./client";

export function abmelden(): void {
  const { refreshToken, isAuthenticated, logout } = useAuthStore.getState();
  if (isAuthenticated) {
    void axios
      .post(
        `${API_BASE_URL}/auth/logout/`,
        refreshToken ? { refresh: refreshToken } : {},
        sitzungsKopf(),
      )
      .catch(() => undefined);
  }
  logout();
}

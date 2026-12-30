/**
 * Datenschutz-Aufsicht (30.12.2026) : „Aktivität“ und „Datenschutz“ lassen sich mit dem Recht
 * `page_datenschutz_aufsicht` ansehen, ändern darf dort nur der App-Administrator (das Backend
 * prüft dasselbe).
 */
import { useAuthStore } from "../store/authStore";

export const SEITE_AUFSICHT = "page_datenschutz_aufsicht";

export function useDarfHandeln(): boolean {
  return useAuthStore((s) => s.user?.role === "super_admin");
}

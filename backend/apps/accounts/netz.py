"""IP-Adresse des Aufrufers — eine einzige Stelle für Protokoll, Sperren und Anmeldeschutz.

Railway ersetzt `X-Forwarded-For` am Eingang (auf DEV am 30.12.2026 mit gefälschten Werten geprüft :
sie kommen nicht an) ; der erste Wert ist die Adresse der Person. `REMOTE_ADDR` ist dort nur die
Adresse des Vorschaltdienstes und für alle gleich. Beim Wechsel des Hosters neu prüfen.
"""

import ipaddress


def client_ip(request) -> str | None:
    kette = request.META.get("HTTP_X_FORWARDED_FOR", "").split(",")
    for wert in (kette[0], request.META.get("REMOTE_ADDR", "")):
        try:
            return str(ipaddress.ip_address(wert.strip()))
        except ValueError:
            continue
    return None


def anmeldename(request, credentials=None) -> str | None:
    """Kennung des Kontos für die Anmeldesperre, unabhängig von Groß- und Kleinschreibung."""
    werte = credentials or getattr(request, "data", None) or request.POST
    name = werte.get("username") or werte.get("email")
    return str(name).strip().lower() if name else None

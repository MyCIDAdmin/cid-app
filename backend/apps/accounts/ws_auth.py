"""
Authentification JWT pour les connexions WebSocket (Django Channels).
Utilisé dès la Phase 3 (Vote temps réel) — ws://app/ws/votes/{id}/, JWT im Unterprotokoll
(SDD §2.3, TDD Phase 3). Mis en place dès la Phase 0 pour que l'ASGI app
soit stable.
"""

from urllib.parse import parse_qs

from channels.auth import AuthMiddlewareStack
from channels.db import database_sync_to_async
from django.contrib.auth.models import AnonymousUser
from rest_framework_simplejwt.tokens import AccessToken

UNTERPROTOKOLL = "cid"


@database_sync_to_async
def get_user_from_token(token: str):
    from django.contrib.auth import get_user_model

    from . import alter

    User = get_user_model()
    try:
        validated = AccessToken(token)
        user = User.objects.get(id=validated["user_id"], is_active=True)
        return user if alter.status(user) == alter.OK else AnonymousUser()
    except Exception:
        return AnonymousUser()


class JWTAuthMiddleware:
    """Anmeldung über das Unterprotokoll `cid, <JWT>` : so steht das Token nicht in der Adresse und
    damit in keinem Serverprotokoll."""

    def __init__(self, inner):
        self.inner = inner

    async def __call__(self, scope, receive, send):
        protokolle = scope.get("subprotocols") or []
        if len(protokolle) == 2 and protokolle[0] == UNTERPROTOKOLL:
            token = protokolle[1]

            async def senden(nachricht):
                # Der Browser verlangt, dass der Server eines der angebotenen Protokolle bestätigt.
                if nachricht["type"] == "websocket.accept":
                    nachricht = {**nachricht, "subprotocol": UNTERPROTOKOLL}
                await send(nachricht)

        else:  # ältere, noch geöffnete Fassungen der Web-App
            query_string = scope.get("query_string", b"").decode()
            token = parse_qs(query_string).get("token", [None])[0]
            senden = send
        scope["user"] = await get_user_from_token(token) if token else AnonymousUser()
        return await self.inner(scope, receive, senden)


def JWTAuthMiddlewareStack(inner):
    return JWTAuthMiddleware(AuthMiddlewareStack(inner))

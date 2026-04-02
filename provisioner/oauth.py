import json
import os
from typing import Callable, Awaitable
from urllib.parse import urlencode

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse


GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"

BASE_SCOPES = [
    "openid",
    "email",
    "profile",
]

SCOPES = {
    "calendar": "https://www.googleapis.com/auth/calendar",
    "gmail": "https://www.googleapis.com/auth/gmail.readonly",
}


def create_oauth_app(
    client_id: str, client_secret: str, redirect_uri: str,
    secrets_dir: str, on_oauth_complete: Callable[[str, dict], Awaitable[None]],
) -> FastAPI:

    app = FastAPI(title="OpenClaw OAuth Handler")

    @app.get("/oauth/start")
    async def oauth_start(state: str, services: str = "calendar"):
        service_list = [s.strip() for s in services.split(",")]
        scope_values = [*BASE_SCOPES, *(SCOPES[s] for s in service_list if s in SCOPES)]
        scope = " ".join(scope_values)
        params = {
            "client_id": client_id, "redirect_uri": redirect_uri,
            "response_type": "code", "scope": scope,
            "access_type": "offline", "prompt": "consent",
            "state": f"{state}:{services}",
        }
        url = f"{GOOGLE_AUTH_URL}?{urlencode(params)}"
        return RedirectResponse(url)

    @app.get("/oauth/callback")
    async def oauth_callback(request: Request, code: str = None, state: str = None):
        if not code:
            return JSONResponse({"error": "Missing authorization code"}, status_code=400)

        parts = state.split(":", 1) if state else ["unknown", "calendar"]
        friend_id = parts[0]
        services = parts[1] if len(parts) > 1 else "calendar"

        async with httpx.AsyncClient() as http_client:
            response = await http_client.post(GOOGLE_TOKEN_URL, data={
                "client_id": client_id, "client_secret": client_secret,
                "code": code, "grant_type": "authorization_code",
                "redirect_uri": redirect_uri,
            })

        if response.status_code != 200:
            return JSONResponse({"error": "Failed to exchange code for tokens"}, status_code=500)

        tokens = response.json()
        email = ""
        access_token = tokens.get("access_token")
        if access_token:
            userinfo_response = await http_client.get(
                GOOGLE_USERINFO_URL,
                headers={"Authorization": f"Bearer {access_token}"},
            )
            if userinfo_response.status_code == 200:
                email = userinfo_response.json().get("email", "")
        friend_secrets_dir = os.path.join(secrets_dir, friend_id)
        os.makedirs(friend_secrets_dir, mode=0o700, exist_ok=True)

        tokens_path = os.path.join(friend_secrets_dir, "google-tokens.json")
        with open(tokens_path, "w") as f:
            json.dump(tokens, f)
        os.chmod(tokens_path, 0o600)

        await on_oauth_complete(friend_id, {
            "tokens": tokens,
            "services": services.split(","),
            "email": email,
        })

        return HTMLResponse(
            "<html><body><h1>All set!</h1>"
            "<p>You can close this window and go back to Telegram.</p>"
            "</body></html>"
        )

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    return app

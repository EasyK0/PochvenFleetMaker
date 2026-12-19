"""EVE SSO (OAuth 2.0 with PKCE) and the few ESI calls the app needs."""
import base64
import hashlib
import http.client
import json
import secrets
import urllib.error
import urllib.parse
import urllib.request

SSO = "https://login.eveonline.com/v2/oauth"
ESI = "https://esi.evetech.net"
SCOPES = "esi-fleets.read_fleet.v1 esi-fleets.write_fleet.v1"
HEADERS = {"User-Agent": "PochvenFleetMaker", "X-Compatibility-Date": "2026-11-19"}
# Public client ID of the PochvenFleetMaker application (PKCE, no secret). Can be overridden in Settings.
DEFAULT_CLIENT_ID = "a79b8f6bcb6941d7872e0ab857e0f117"


class EsiError(Exception):
    def __init__(self, status, message):
        super().__init__(f"{status}: {message}")
        self.status = status
        self.message = message


def _b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _window_seconds(limit):
    """'150/15m' -> seconds one request "costs" if the bucket is spent evenly."""
    try:
        count, window = limit.split("/")
        seconds = int(window[:-1]) * {"s": 1, "m": 60, "h": 3600}[window[-1]]
        return seconds / int(count)
    except (ValueError, KeyError, ZeroDivisionError):
        return 0


class Esi:
    def __init__(self):
        self.token_cost = 0  # seconds per rate-limit token, learned from response headers
        self.cache = {}      # url -> (ETag, raw body), so an unchanged answer is not sent again

    def _call(self, method, url, token=None, body=None, form=None, cached=False):
        headers = dict(HEADERS)
        if cached and url in self.cache:
            headers["If-None-Match"] = self.cache[url][0]
        data = None
        if form is not None:
            data = urllib.parse.urlencode(form).encode()
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        elif body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        if token:
            headers["Authorization"] = "Bearer " + token
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                raw = resp.read()
                limit = resp.headers.get("X-Ratelimit-Limit")
                if limit and url.startswith(ESI + "/fleets"):
                    self.token_cost = _window_seconds(limit)
                if cached and resp.headers.get("ETag"):
                    self.cache = {url: (resp.headers["ETag"], raw)}
        except urllib.error.HTTPError as e:
            if e.code == 304 and url in self.cache:
                return json.loads(self.cache[url][1])
            raw = e.read()
            try:
                info = json.loads(raw)
                message = info.get("error_description") or info.get("error") or str(info)
            except (ValueError, AttributeError):
                message = raw.decode("utf-8", "replace")[:200] or e.reason
            raise EsiError(e.code, message) from None
        except (OSError, http.client.HTTPException) as e:  # no answer, dropped connection, cut-off reply
            raise EsiError(0, str(getattr(e, "reason", e)) or type(e).__name__) from None
        try:
            return json.loads(raw) if raw else None
        except ValueError:
            raise EsiError(0, "unreadable reply") from None

    # --- SSO ---
    def login_url(self, client_id, redirect):
        verifier = secrets.token_urlsafe(48)
        state = secrets.token_urlsafe(16)
        query = urllib.parse.urlencode({
            "response_type": "code",
            "redirect_uri": redirect,
            "client_id": client_id,
            "scope": SCOPES,
            "state": state,
            "code_challenge": _b64(hashlib.sha256(verifier.encode()).digest()),
            "code_challenge_method": "S256",
        })
        return f"{SSO}/authorize?{query}", state, verifier

    def exchange(self, client_id, code, verifier):
        return self._call("POST", SSO + "/token", form={
            "grant_type": "authorization_code", "code": code,
            "client_id": client_id, "code_verifier": verifier})

    def refresh(self, client_id, refresh_token):
        return self._call("POST", SSO + "/token", form={
            "grant_type": "refresh_token", "refresh_token": refresh_token,
            "client_id": client_id})

    @staticmethod
    def who(access_token):
        """Character id and name from the access token we just got from the SSO."""
        part = access_token.split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))
        return int(claims["sub"].rsplit(":", 1)[1]), claims["name"]

    # --- fleet ---
    def fleet_of(self, character_id, token):
        try:
            return self._call("GET", f"{ESI}/characters/{character_id}/fleet", token)
        except EsiError as e:
            if e.status == 404:
                return None
            raise

    def members(self, fleet_id, token):
        return self._call("GET", f"{ESI}/fleets/{fleet_id}/members", token, cached=True)

    def wings(self, fleet_id, token):
        return self._call("GET", f"{ESI}/fleets/{fleet_id}/wings", token)

    def create_wing(self, fleet_id, token):
        return self._call("POST", f"{ESI}/fleets/{fleet_id}/wings", token)["wing_id"]

    def create_squad(self, fleet_id, token, wing_id):
        return self._call("POST", f"{ESI}/fleets/{fleet_id}/wings/{wing_id}/squads", token)["squad_id"]

    def invite(self, fleet_id, token, body):
        self._call("POST", f"{ESI}/fleets/{fleet_id}/members", token, body=body)

    def move(self, fleet_id, token, character_id, body):
        self._call("PUT", f"{ESI}/fleets/{fleet_id}/members/{character_id}", token, body=body)

    def kick(self, fleet_id, token, character_id):
        self._call("DELETE", f"{ESI}/fleets/{fleet_id}/members/{character_id}", token)

    # --- public lookups ---
    def ids(self, names):
        found = self._call("POST", ESI + "/universe/ids", body=list(names)) or {}
        return {c["name"]: c["id"] for c in found.get("characters", [])}

    def names(self, ids):
        return {r["id"]: r["name"] for r in self._call("POST", ESI + "/universe/names", body=list(ids))}

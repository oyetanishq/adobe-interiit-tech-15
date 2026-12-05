"""Our own LiveKit server, for Study Together calls (docs/community/circle-video-calls.md).

Three small things, without the LiveKit SDK (it would add aiohttp and protobuf for three calls):
- access tokens: a JWT signed with the API secret (HS256), which says who may join which room and what they may send;
- webhooks: LiveKit signs each one with the same secret, and puts the SHA-256 of the body inside the token;
- the room service (create and delete a room) over LiveKit's Twirp API, with a short-lived admin token.

The api only ever talks to our own LiveKit (livekit_url, inside compose). Nothing here leaves the stack.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Any

import httpx

from api.config import get_settings

# What a member may send in a call: camera, mic and screen; data for chat and captions. No files.
SOURCES = ["camera", "microphone", "screen_share", "screen_share_audio"]


class LiveKitError(RuntimeError):
    pass


def enabled() -> bool:
    s = get_settings()
    return bool(s.livekit_api_key and s.livekit_api_secret and s.livekit_public_url)


def room_name(circle_id: int, session_id: int) -> str:
    return f"circle-{circle_id}-s{session_id}"


def parse_room(name: str) -> tuple[int, int] | None:
    """(circle id, session id) from a room name we made, or None."""
    head, _, rest = name.partition("-")
    circle, _, sess = rest.partition("-s")
    if head != "circle" or not circle.isdigit() or not sess.isdigit():
        return None
    return int(circle), int(sess)


# ── JWT (HS256) ──────────────────────────────────────────────────────────────


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def encode(claims: dict[str, Any], secret: str) -> str:
    head = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    body = _b64(json.dumps(claims, separators=(",", ":")).encode())
    sig = hmac.new(secret.encode(), f"{head}.{body}".encode(), hashlib.sha256).digest()
    return f"{head}.{body}.{_b64(sig)}"


def decode(token: str, secret: str, now: float | None = None) -> dict[str, Any]:
    """The claims of a token we (or LiveKit) signed with `secret`. Raises LiveKitError when it is not valid."""
    try:
        head, body, sig = token.split(".")
        header = json.loads(_unb64(head))
        claims = json.loads(_unb64(body))
    except (ValueError, json.JSONDecodeError) as e:
        raise LiveKitError("malformed token") from e
    if header.get("alg") != "HS256":
        raise LiveKitError("unexpected algorithm")
    want = hmac.new(secret.encode(), f"{head}.{body}".encode(), hashlib.sha256).digest()
    if not hmac.compare_digest(want, _unb64(sig)):
        raise LiveKitError("bad signature")
    t = time.time() if now is None else now
    if "exp" in claims and t > float(claims["exp"]) + 10:
        raise LiveKitError("expired")
    if "nbf" in claims and t < float(claims["nbf"]) - 10:
        raise LiveKitError("not yet valid")
    return claims


def join_token(*, identity: str, name: str, room: str, ttl_s: int = 2 * 3600, metadata: str = "", now: float | None = None) -> str:
    """An access token to join one room, sending camera, mic, screen and data (chat, captions), nothing else."""
    s = get_settings()
    t = int(time.time() if now is None else now)
    claims = {
        "iss": s.livekit_api_key,
        "sub": identity,
        "name": name,
        "nbf": t - 5,
        "exp": t + ttl_s,
        "metadata": metadata,
        "video": {
            "room": room,
            "roomJoin": True,
            "canSubscribe": True,
            "canPublish": True,
            "canPublishData": True,
            "canPublishSources": SOURCES,
            "canUpdateOwnMetadata": True,  # raise hand is a participant attribute
        },
    }
    return encode(claims, s.livekit_api_secret)


def _admin_token(room: str = "") -> str:
    s = get_settings()
    t = int(time.time())
    video: dict[str, Any] = {"roomCreate": True, "roomList": True, "roomAdmin": True}
    if room:
        video["room"] = room
    return encode({"iss": s.livekit_api_key, "sub": "kibo-api", "nbf": t - 5, "exp": t + 60, "video": video}, s.livekit_api_secret)


# ── Webhooks ─────────────────────────────────────────────────────────────────


def verify_webhook(body: bytes, auth: str | None) -> dict[str, Any]:
    """The event in a webhook LiveKit sent, after checking its signature and that the body is the one it signed."""
    s = get_settings()
    if not auth:
        raise LiveKitError("no Authorization header")
    token = auth.removeprefix("Bearer ").strip()
    claims = decode(token, s.livekit_api_secret)
    if claims.get("iss") != s.livekit_api_key:
        raise LiveKitError("token from another key")
    digest = base64.b64encode(hashlib.sha256(body).digest()).decode()
    if not hmac.compare_digest(str(claims.get("sha256", "")), digest):
        raise LiveKitError("body does not match its signature")
    try:
        return json.loads(body)
    except json.JSONDecodeError as e:
        raise LiveKitError("body is not JSON") from e


# ── Room service ─────────────────────────────────────────────────────────────


def _call(method: str, payload: dict[str, Any], room: str = "") -> dict[str, Any]:
    url = f"{get_settings().livekit_url.rstrip('/')}/twirp/livekit.RoomService/{method}"
    try:
        r = httpx.post(url, json=payload, headers={"Authorization": f"Bearer {_admin_token(room)}"}, timeout=5)
    except httpx.HTTPError as e:
        raise LiveKitError(f"LiveKit unreachable: {e}") from e
    if r.status_code >= 400:
        raise LiveKitError(f"LiveKit {method} failed ({r.status_code}): {r.text[:200]}")
    return r.json() if r.content else {}


def create_room(room: str, max_participants: int, empty_timeout_s: int = 300) -> None:
    _call("CreateRoom", {"name": room, "max_participants": max_participants, "empty_timeout": empty_timeout_s})


def delete_room(room: str) -> None:
    try:
        _call("DeleteRoom", {"room": room}, room)
    except LiveKitError as e:
        if "404" not in str(e) and "not_found" not in str(e):
            raise

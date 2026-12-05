"""Connected assistants (docs/mcp/README.md): the student's tokens for Kibo's MCP server (api/mcp_server.py).

- GET lists them: name, scopes, when made and last used. Never the token.
- POST makes one and returns the token once; only its SHA-256 is kept. Students only.
- DELETE revokes one: its row is deleted, and the next call with it gets a 401.

Making a token is the student's consent for that assistant to read their data (and, with `propose`, to store
previews they accept or reject in Kibo). Delete profile (api/reset.py) removes them with the rest.
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from api.db import Db
from api.mcp_server import hash_token, new_token
from api.security import CurrentStudent

router = APIRouter(prefix="/api/me/mcp-tokens", tags=["mcp"])

MAX_LIVE = 10
COLUMNS = "id, name, scopes, created_at, last_used_at"


class TokenIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    propose: bool = False


def _public(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "name": row["name"],
        "scopes": list(row["scopes"]),
        "created_at": row["created_at"].isoformat(),
        "last_used_at": row["last_used_at"].isoformat() if row["last_used_at"] else None,
    }


@router.get("")
def tokens(user: CurrentStudent, db: Db) -> list[dict[str, Any]]:
    rows = db.execute(f"SELECT {COLUMNS} FROM mcp_tokens WHERE user_id = %s ORDER BY id DESC", (user["id"],)).fetchall()  # noqa: S608 - fixed columns
    return [_public(r) for r in rows]


@router.post("", status_code=status.HTTP_201_CREATED)
def make(body: TokenIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    name = body.name.strip()
    if not name:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Give the assistant a name")
    live = db.execute("SELECT count(*) AS n FROM mcp_tokens WHERE user_id = %s", (user["id"],)).fetchone()["n"]
    if live >= MAX_LIVE:
        raise HTTPException(status.HTTP_409_CONFLICT, f"You have {MAX_LIVE} connected assistants. Revoke one first.")
    token = new_token()
    scopes: list[Literal["read", "propose"]] = ["read", "propose"] if body.propose else ["read"]
    row = db.execute(
        f"INSERT INTO mcp_tokens (user_id, name, token_hash, scopes) VALUES (%s, %s, %s, %s) RETURNING {COLUMNS}",  # noqa: S608 - fixed columns
        (user["id"], name, hash_token(token), scopes),
    ).fetchone()
    return {**_public(row), "token": token}


@router.delete("/{token_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke(token_id: int, user: CurrentStudent, db: Db) -> None:
    row = db.execute(
        "DELETE FROM mcp_tokens WHERE id = %s AND user_id = %s RETURNING id",
        (token_id, user["id"]),
    ).fetchone()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such token")

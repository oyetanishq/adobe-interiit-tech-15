"""Streak Rewards and skill trophies (api/rewards.py, docs/achievements/README.md).

GET returns the wallet; the POSTs buy, wear and use rewards and return the new wallet. Every POST re-checks the rules
on the server under a row lock, so two buys at once spend the EXP once.
"""

from __future__ import annotations

from datetime import date
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from api import engine
from api import rewards as r
from api.db import Db
from api.routes import dashboard
from api.security import CurrentStudent

router = APIRouter(prefix="/api/me/rewards", tags=["rewards"])


def _reflected(db: Db, uid: int) -> set[str]:
    return {row["day"].isoformat() for row in db.execute("SELECT day FROM check_ins WHERE user_id = %s", (uid,)).fetchall()}


def _inputs(db: Db, uid: int, data: dict[str, Any]) -> tuple[date, set[str], dict[str, Any]]:
    today = engine.today_for(db, uid)
    learned = dashboard._learning_days(db, uid, today)
    return today, learned, dashboard._streak(db, uid, today, data, _reflected(db, uid))


def _wallet(db: Db, uid: int) -> dict[str, Any]:
    data = dashboard._state(db, uid)
    today, learned, streak = _inputs(db, uid, data)
    return r.wallet(data, learned, streak, today.isoformat())


def _change(db: Db, uid: int, edit) -> dict[str, Any]:
    """Run `edit(data, today, learned, streak) -> {key: value}` with the student's dashboard_state row locked, write
    the keys it returns, and give back the new wallet. A refusal is a 409 with the rule's message."""
    with db.transaction():
        db.execute("INSERT INTO dashboard_state (user_id, data) VALUES (%s, '{}'::jsonb) ON CONFLICT (user_id) DO NOTHING", (uid,))
        db.execute("SELECT 1 FROM dashboard_state WHERE user_id = %s FOR UPDATE", (uid,))
        data = dashboard._state(db, uid)
        today, learned, streak = _inputs(db, uid, data)
        try:
            changes = edit(data, today, learned, streak)
        except r.Refused as exc:
            raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
        for key, value in changes.items():
            dashboard._patch_state(db, uid, key, value)
    return _wallet(db, uid)


def _keep_trophies(data: dict[str, Any], state: dict[str, Any]) -> dict[str, Any]:
    """`rewards` as stored, with the edit's redeemed/equipped (trophy dates are written by GET /trophies only)."""
    return {**state, "trophies": r.stored(data)["trophies"]}


@router.get("")
def get_rewards(user: CurrentStudent, db: Db) -> dict[str, Any]:
    return _wallet(db, user["id"])


class RedeemIn(BaseModel):
    item: Literal["shield", "frame", "scout"]


@router.post("/redeem")
def redeem(body: RedeemIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    return _change(db, user["id"], lambda data, today, learned, streak: {"rewards": _keep_trophies(data, r.redeem(data, learned, streak, today.isoformat(), body.item))})


class EquipIn(BaseModel):
    item: Literal["scarf", "victory", "frame", "scout"]
    on: bool


@router.post("/equip")
def equip(body: EquipIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    return _change(db, user["id"], lambda data, today, learned, streak: {"rewards": _keep_trophies(data, r.equip(data, learned, streak, today.isoformat(), body.item, body.on))})


class ShieldIn(BaseModel):
    day: date


@router.post("/shield")
def shield(body: ShieldIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    """Cover a missed day with a Streak Shield: the day the streak could still save (as a repair would)."""
    return _change(db, user["id"], lambda data, today, learned, streak: {"shields": r.use_shield(data, learned, streak, body.day.isoformat(), today.isoformat())})


@router.get("/trophies")
def get_trophies(user: CurrentStudent, db: Db) -> dict[str, Any]:
    """The skill trophies on Mastery → Achievements, read off the Mastery view. The first day each was earned is
    stored, so it survives the evidence dropping later. No goal yet: every trophy is locked."""
    from api import mastery as m

    uid = user["id"]
    try:
        view = m.mastery(db, uid)
    except LookupError:
        view = None
    data = dashboard._state(db, uid)
    first = r.stored(data)["trophies"]
    items = r.trophies(view, first)
    new = {t["id"]: engine.today_for(db, uid).isoformat() for t in items if t["earned"] and t["id"] not in first}
    if new:
        with db.transaction():
            db.execute("INSERT INTO dashboard_state (user_id, data) VALUES (%s, '{}'::jsonb) ON CONFLICT (user_id) DO NOTHING", (uid,))
            db.execute("SELECT 1 FROM dashboard_state WHERE user_id = %s FOR UPDATE", (uid,))
            fresh = dashboard._state(db, uid)
            stored = r.stored(fresh)
            stored["trophies"] = {**new, **stored["trophies"]}
            dashboard._patch_state(db, uid, "rewards", stored)
        items = r.trophies(view, stored["trophies"])
    # `new_ids`: earned since the page last asked, so the shelf can play their reveal once
    return {"goal": view["goal"]["name"] if view else None, "trophies": items, "new_ids": sorted(new)}

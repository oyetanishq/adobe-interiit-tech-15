from fastapi import APIRouter, HTTPException, Request, Response, status
from psycopg.errors import UniqueViolation

from api.db import Db
from api.schemas import Login, NewAccount, UserOut
from pydantic import BaseModel, Field

from api.security import AVATAR_SQL, CurrentUser, current_session_id, end_session, password_hash, revoke_user_sessions, start_session

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(body: NewAccount, db: Db, request: Request, response: Response) -> UserOut:
    """Create an admin account and log it in. Open to anyone for now; students are created by admins."""
    try:
        user = db.execute(
            "INSERT INTO users (email, password_hash, role, name) VALUES (%s, %s, 'admin', %s) RETURNING id, email, name, role, buddy",
            (body.email, password_hash.hash(body.password), body.name),
        ).fetchone()
    except UniqueViolation:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered") from None
    assert user is not None  # INSERT ... RETURNING always returns the row
    start_session(request, response, user["id"])
    return UserOut.model_validate(user)


@router.post("/login")
def login(body: Login, db: Db, request: Request, response: Response) -> UserOut:
    """Log in as an admin or a student."""
    user = db.execute(f"SELECT id, email, name, role, buddy, password_hash, (role <> 'student' OR onboarded_at IS NOT NULL) AS onboarded, {AVATAR_SQL} "
        "FROM users WHERE email = %s", (body.email,)).fetchone()
    # Same answer for an unknown email and a wrong password
    if user is None or not password_hash.verify(body.password, user["password_hash"]):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    start_session(request, response, user["id"])
    return UserOut.model_validate(user)  # password_hash is dropped by the model


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, response: Response) -> None:
    # Return None (not a new Response) so the cookie deletion on `response` is sent
    end_session(request, response)


@router.get("/me")
def me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)


class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)


@router.post("/password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(body: PasswordChange, user: CurrentUser, db: Db, request: Request) -> None:
    """Change the password (Profile & settings). The current one must be right; every other session is logged out,
    this one stays."""
    row = db.execute("SELECT password_hash FROM users WHERE id = %s", (user["id"],)).fetchone()
    if row is None or not password_hash.verify(body.current_password, row["password_hash"]):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Your current password is wrong.")
    if body.new_password == body.current_password:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The new password is the same as the current one.")
    db.execute("UPDATE users SET password_hash = %s WHERE id = %s", (password_hash.hash(body.new_password), user["id"]))
    revoke_user_sessions(user["id"], keep=current_session_id(request))

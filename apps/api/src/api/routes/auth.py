from fastapi import APIRouter, HTTPException, Request, Response, status
from psycopg.errors import UniqueViolation

from api.db import Db
from api.schemas import Login, NewAccount, UserOut
from api.security import AVATAR_SQL, CurrentUser, end_session, password_hash, start_session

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

"""Request and response bodies for the auth and admin routes."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, EmailStr, Field, StringConstraints
from pydantic.networks import validate_email
from pydantic_core import PydanticCustomError

# Lower-cased so the UNIQUE email column is effectively case-insensitive (the table also checks it).
# EmailStr also normalises the address (e.g. punycode domains back to Unicode, which Chrome sends).
# It rejects reserved domains like .test and localhost; use example.com for test accounts.
Email = Annotated[EmailStr, AfterValidator(str.lower)]


def login_email(value: str) -> str:
    """Normalise exactly like Email so the lookup matches what was stored; malformed input just won't match."""
    try:
        return validate_email(value)[1].lower()
    except PydanticCustomError:
        return value.strip().lower()


class NewAccount(BaseModel):
    """Body for admin registration and for an admin creating a student."""

    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    email: Email
    password: Annotated[str, Field(min_length=8, max_length=128)]


class Login(BaseModel):
    # Not EmailStr: malformed input gets the same 401 as a wrong password instead of a 422.
    email: Annotated[str, AfterValidator(login_email)]
    password: str


class UserOut(BaseModel):
    id: int
    email: str
    name: str
    role: Literal["admin", "student"]


class StudentOut(BaseModel):
    id: int
    name: str
    email: str


class SessionOut(BaseModel):
    id: str  # sha256 of the cookie token; can't be used to log in
    created_at: datetime
    user_agent: str
    ip: str
    current: bool  # the session making this request

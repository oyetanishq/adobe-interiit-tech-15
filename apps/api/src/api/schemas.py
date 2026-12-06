"""Request and response bodies for the auth and admin routes."""

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, EmailStr, Field, StringConstraints
from pydantic.networks import validate_email
from pydantic_core import PydanticCustomError

# Lower-cased so the UNIQUE email column is effectively case-insensitive (the table also checks it).
# EmailStr also normalises the address (e.g. punycode domains back to Unicode, which Chrome sends).
# It rejects reserved domains like .test and localhost; every account uses @mycollege.edu (migration 0035).
Email = Annotated[EmailStr, AfterValidator(str.lower)]


def login_email(value: str) -> str:
    """Normalise exactly like Email so the lookup matches what was stored; malformed input just won't match."""
    try:
        return validate_email(value)[1].lower()
    except PydanticCustomError:
        return value.strip().lower()


Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
# Upper-cased so the UNIQUE roll_no column is effectively case-insensitive (the table also checks it)
RollNo = Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, min_length=1, max_length=20, pattern=r"^[A-Za-z0-9][A-Za-z0-9/_-]*$")]


class NewAccount(BaseModel):
    """Body for admin registration."""

    name: Name
    email: Email
    password: Annotated[str, Field(min_length=8, max_length=128)]


class ProfileFields(BaseModel):
    """The academic profile an admin enters. Everything else on a profile is worked out from the course rows."""

    roll_no: RollNo
    programme_id: str
    admission_year: Annotated[int, Field(ge=2000, le=2100)]  # the batch
    current_semester: Annotated[int, Field(ge=1)]  # where the student actually is; also checked against the programme
    honours: bool = False


class NewStudent(NewAccount, ProfileFields):
    """Body for an admin creating a student: the account and its academic profile together."""


class StudentUpdate(ProfileFields):
    """Body for an admin editing a student. Also creates the profile of an account that has none."""

    name: Name


class NewCourseRow(BaseModel):
    """Body for recording one attempt at a course. The attempt number is worked out by the server."""

    course_id: str
    semester: Annotated[int, Field(ge=1)]  # the student's semester when they took it
    slot_id: str | None = None  # for an elective: the slot it fills
    grade: str | None = None  # None while the course is in progress


class CourseRowUpdate(BaseModel):
    grade: str | None  # required; None clears the grade


class Login(BaseModel):
    # Not EmailStr: malformed input gets the same 401 as a wrong password instead of a 422.
    email: Annotated[str, AfterValidator(login_email)]
    password: str


class UserOut(BaseModel):
    id: int
    email: str
    name: str
    role: Literal["admin", "student"]
    onboarded: bool = True  # students only: False until they finish onboarding
    buddy: Literal["penguin", "rabbit", "fox", "dragon", "owl", "cat"] = "penguin"  # the companion character
    avatar: int | None = None  # the profile photo's version (when it last changed, ms); None without one


class ProfileSummary(BaseModel):
    roll_no: str
    programme_id: str
    programme_name: str
    admission_year: int
    current_semester: int
    honours: bool


class StudentOut(BaseModel):
    """A row of the admin's student list."""

    id: int
    name: str
    email: str
    profile: ProfileSummary | None  # None for an account with no academic profile yet
    cgpa: float | None
    active_backlogs: int
    total_backlogs: int


class ProgrammeOut(BaseModel):
    id: str
    name: str
    degree: str
    department_id: str
    department_name: str
    semesters: int


class ProfileOut(BaseModel):
    roll_no: str
    programme: ProgrammeOut
    admission_year: int
    current_semester: int
    honours: bool


class CourseLine(BaseModel):
    """One line of a semester: an attempt at a course, or a course or elective slot with nothing recorded yet."""

    row_id: int | None  # None when nothing is recorded
    course_id: str | None  # None for an elective slot with no course chosen
    name: str
    credits: int
    counts: bool  # towards credits, SGPA and CGPA (activity courses don't)
    slot_id: str | None  # the elective slot this line fills, or stands for
    slot_name: str | None
    attempt: int
    grade: str | None
    status: Literal["passed", "failed", "in progress", "ungraded", "not chosen"]
    source: str | None  # who recorded it: institute (seed) or admin


class SemesterOut(BaseModel):
    semester: int
    credits: int  # registered
    sgpa: float | None
    courses: list[CourseLine]


class CourseRef(BaseModel):
    course_id: str
    name: str


class RecordOut(BaseModel):
    """Everything worked out from the course rows. None of it is stored."""

    year: int  # year of study
    expected_semester: int  # where the admission year says the batch is today
    semesters_behind: int
    cgpa: float | None
    credits_earned: int
    active_backlogs: list[CourseRef]
    total_backlogs: list[CourseRef]  # includes the active ones
    ungraded: int  # lines of earlier semesters with no grade
    semesters: list[SemesterOut]


class StudentProfile(BaseModel):
    id: int
    name: str
    email: str
    profile: ProfileOut | None  # both None for an account with no academic profile yet
    record: RecordOut | None
    # after an admin's edit: what re-processing did (api.routes.admin.summary); None on a plain read
    reprocessed: dict[str, Any] | None = None


class CourseOut(BaseModel):
    id: str
    programme_id: str
    semester: int
    name: str
    ltp: str
    credits: int
    kind: str
    slots: list[str]  # for an option: the elective slots it can fill


class GradeOut(BaseModel):
    grade: str
    points: int | None  # None for pass/fail grades
    passes: bool


class CatalogueOut(BaseModel):
    programmes: list[ProgrammeOut]
    grades: list[GradeOut]
    courses: list[CourseOut]


class SessionOut(BaseModel):
    id: str  # sha256 of the cookie token; can't be used to log in
    created_at: datetime
    user_agent: str
    ip: str
    current: bool  # the session making this request

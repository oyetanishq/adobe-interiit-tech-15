from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# The repo root (apps/api/src/api/config.py -> repo root): the only .env file, and data/ (seed files, question bank).
# Inside the Docker image there is no repo root: the Dockerfile and compose set every path, and a missing .env
# is skipped.
_HERE = Path(__file__).resolve()
REPO = _HERE.parents[4] if len(_HERE.parents) > 4 else Path("/nonexistent")
ROOT_ENV = REPO / ".env"
DATA = REPO / "data"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT_ENV, extra="ignore")

    host: str = "0.0.0.0"
    port: int = 8080
    reload: bool = False
    cors_origins: list[str] = ["http://localhost:5173"]

    # Defaults match docker-compose.yml (127.0.0.1, not localhost, so ::1 can't hit another local server)
    database_url: str = "postgresql://buddy:buddy@127.0.0.1:5432/buddy"
    redis_url: str = "redis://127.0.0.1:6379/0"
    # Postgres connections per api process (api/db.py); times the processes, keep it below max_connections (100)
    db_pool_size: int = 30
    db_pool_timeout_s: float = 30  # waiting longer than this for a free connection answers 503
    session_ttl_seconds: int = 7 * 24 * 3600
    cookie_secure: bool = False  # true once served over https

    # What goes into the database: one CSV per table, data/seed/<schema>/<table>.csv, loaded by api.seed
    seed_dir: str = str(DATA / "seed")
    # What the app reads as files and never stores: the knowledge base (domains, the course catalogue, rules,
    # calendar, timetable), the question bank, opportunities and the studio
    kb_dir: str = str(DATA / "knowledge_base")
    seed_admin_name: str = "Admin"
    seed_admin_email: str = "admin@mycollege.edu"
    seed_admin_password: str = "admin12345"
    seed_student_password: str = "student123"

    # The course catalogue (courses.csv) and institute rules (rules.json), loaded into courses and grade_scale by
    # api.seed. They are the roadmap engine's own knowledge base files, so there is one copy of each.
    catalogue_dir: str = str(DATA / "knowledge_base")

    # The roadmap engine reads its whole seed folder (skills, topics, modules, goals, calendar, policy).
    engine_seed_dir: str = str(DATA / "knowledge_base")
    # The engine's "today": empty means the real date. The seed calendar runs from July 2025 to May 2029.
    app_today: str = ""  # empty: the real date. The tests pin it (tests/conftest.py); nothing else sets it
    # The timezone "today" and "now" are read on (api/clock.py) when the student's own is unknown. The server runs in
    # UTC; the students are in India.
    app_tz: str = "Asia/Kolkata"

    # The question bank (data/knowledge_base/questions/*.jsonl): synced into the questions table at startup (api.questions)
    questions_dir: str = str(DATA / "knowledge_base" / "questions")
    # where api.bank reads questions: "db" (the questions table, always in the app) or "seed" (the files directly,
    # for tests and scripts that run without a database)
    questions_source: str = "db"
    # Interview Studio's own seed (docs/assessment/ai-interviewer.md): HR, pitch, motivation, situational and format questions,
    # templates with slots, and the technology-name list. Kept with the question bank, in data/knowledge_base/questions/interview
    # (a folder, so the bank and the grader, which read only the top-level *.jsonl, skip it). Empty means that folder
    # under questions_dir. Synced into interview_items at startup.
    interview_dir: str = ""
    # The largest resume or job description read, in characters (after a PDF becomes text)
    interview_max_input: int = 12000
    # The practical grader (C++/Python, SQL, notebooks, DWSIM, FreeCAD, OpenFOAM). Empty disables practical submissions.
    grader_url: str = "http://127.0.0.1:8090"

    # LLM, through LiteLLM. No defaults for the model or key: chat is off until they are set.
    llm_model: str = ""
    llm_api_key: str = ""
    llm_api_base: str = ""
    llm_timeout_s: float = 60
    # The most tokens one reply may use, per kind of call. A reasoning model's thinking counts toward this too, so
    # leave room for it; it is a ceiling, not a target, and only what is used is paid for. A reply that is still
    # cut off is retried once with twice the room (api/memory/llm.py).
    llm_max_tokens_buddy: int = 4000  # My Buddy chat, tool calls included
    llm_max_tokens_written: int = 3000  # grading a written answer
    llm_max_tokens_memory: int = 6000  # folding a chat into the buddy's memory notes
    llm_max_tokens_profile: int = 2500  # rewriting the learner profile from the notes
    llm_max_tokens_bell: int = 2000  # writing a bell notification

    # Study Together video calls (api/livekit.py, docs/community/circle-video-calls.md): our own LiveKit server.
    # Empty key or secret turns calls off (sessions can still be scheduled). livekit_url is how the api reaches it
    # (rooms, from inside compose); livekit_public_url is what the browser connects to. The defaults match
    # docker-compose.yml's LiveKit, so `make dev` works as is.
    livekit_url: str = "http://127.0.0.1:7880"
    livekit_public_url: str = "ws://localhost:7880"
    livekit_api_key: str = "kibo-dev"
    livekit_api_secret: str = "kibo-dev-secret-change-me-0123456789abcdef"

    # The proactive buddy's background checks (api/proactive.py). Off in tests or a second worker if wanted.
    buddy_loop: bool = True
    # the data-change listener (api/reprocess.py): re-processes edits made outside the admin routes, such as in Adminer
    data_changes_loop: bool = True


@lru_cache
def get_settings() -> Settings:
    return Settings()

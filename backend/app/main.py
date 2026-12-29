"""MicroMentor REST API. Each learner owns their profile and progress."""
import json
import os
import secrets
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Annotated
from uuid import uuid4

import jwt
from fastapi import Depends, FastAPI, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, EmailStr, Field, StringConstraints
from pwdlib import PasswordHash
from sqlalchemy import (
    JSON, Boolean, Date, DateTime, ForeignKey, Integer, String, Text,
    UniqueConstraint, case, create_engine, func, inspect, select, text, update,
)
from sqlalchemy.engine import URL
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import (
    DeclarativeBase, Mapped, Session, joinedload, mapped_column, relationship,
    sessionmaker,
)
from .catalog import load_catalog
from .progress import MOSCOW, apply_progress


def database_url() -> URL | str:
    if url := os.getenv("DATABASE_URL"):
        return url
    if host := os.getenv("DB_HOST"):
        return URL.create(
            "postgresql+psycopg", username=os.environ["POSTGRES_USER"],
            password=os.environ["POSTGRES_PASSWORD"], host=host, port=5432,
            database=os.environ["POSTGRES_DB"],
        )
    return "sqlite+pysqlite:///./micromentor.db"


JWT_SECRET = os.getenv("JWT_SECRET")
if not JWT_SECRET and not (os.getenv("DATABASE_URL") or os.getenv("DB_HOST")):
    JWT_SECRET = secrets.token_urlsafe(48)
if not JWT_SECRET or len(JWT_SECRET) < 32 or JWT_SECRET.startswith(("development-secret", "replace-with-")):
    raise RuntimeError("Set a random JWT_SECRET of at least 32 characters")

engine = create_engine(database_url(), pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine)
pw = PasswordHash.recommended()
security = HTTPBearer(auto_error=False)
example = json.loads(Path(__file__).with_name("sample-progress.json").read_text(encoding="utf-8"))
source = os.environ.get("COURSE_EXPORT_DIR")
catalog = load_catalog(Path(source) if source else None, example["completedLessons"])
descriptions = {item["id"]: item.get("description", "") for item in catalog}
course_order = {item["id"]: i for i, item in enumerate(catalog)}
active_lessons = {lesson["id"] for item in catalog for lesson in item["lessons"]}
legacy_ids = {
    f"{old}-{i}": f"{new}_lesson_{i:02d}"
    for old, new in (("sql", "sql"), ("python", "py")) for i in range(1, 5)
}


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    points: Mapped[int] = mapped_column(Integer, default=0)
    current_streak: Mapped[int] = mapped_column(Integer, default=0)
    best_streak: Mapped[int] = mapped_column(Integer, default=0)
    last_study_date: Mapped[date | None] = mapped_column(Date)
    achievements: Mapped[list] = mapped_column(JSON, default=list)


class Course(Base):
    __tablename__ = "courses"
    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(100))


class Lesson(Base):
    __tablename__ = "lessons"
    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    course_id: Mapped[str] = mapped_column(ForeignKey("courses.id"))
    title: Mapped[str] = mapped_column(String(250))
    content: Mapped[str] = mapped_column(Text)
    questions: Mapped[list] = mapped_column(JSON, default=list)
    position: Mapped[int] = mapped_column(Integer, default=0)
    course: Mapped[Course] = relationship()


class Completion(Base):
    __tablename__ = "completions"
    __table_args__ = (UniqueConstraint("user_id", "lesson_id"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    lesson_id: Mapped[str] = mapped_column(ForeignKey("lessons.id", ondelete="CASCADE"))
    completed_on: Mapped[date | None] = mapped_column(Date)


def bootstrap() -> None:
    # Keep stable IDs across restarts. Never delete historical completions or other courses.
    with engine.begin() as conn:
        if conn.dialect.name == "postgresql":
            conn.execute(text("SELECT pg_advisory_xact_lock(80201901)"))
        Base.metadata.create_all(conn)
        if conn.dialect.name == "postgresql":
            column = next(c for c in inspect(conn).get_columns("completions")
                          if c["name"] == "completed_on")
            if not column["nullable"]:
                conn.execute(text("ALTER TABLE completions ALTER COLUMN completed_on DROP NOT NULL"))
        with Session(bind=conn) as db, db.begin():
            for item in catalog:
                course = db.merge(Course(id=item["id"], title=item["title"], category=item["category"]))
                for pos, lesson in enumerate(item["lessons"]):
                    db.merge(Lesson(
                        id=lesson["id"], course_id=course.id, position=pos,
                        title=lesson["title"], content=lesson["content"],
                        questions=lesson["questions"],
                    ))
            # Retain credit from the first Docker release. Historical courses that
            # have no equivalent stay in the database, outside the active catalog.
            db.flush()
            for old, new in legacy_ids.items():
                if new in active_lessons:
                    credited = select(Completion.user_id).where(Completion.lesson_id == new)
                    db.execute(update(Completion).where(
                        Completion.lesson_id == old,
                        Completion.user_id.not_in(credited)
                    ).values(lesson_id=new).execution_options(synchronize_session=False))


@asynccontextmanager
async def lifespan(_: FastAPI):
    bootstrap()
    try:
        yield
    finally:
        engine.dispose()


app = FastAPI(title="MicroMentor API", version="1.2.0", lifespan=lifespan)
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class Registration(Credentials):
    name: Name | None = None
    demoProgress: bool = False


class Rename(BaseModel):
    name: Name


class CompletionInput(BaseModel):
    lessonId: str = Field(min_length=1, max_length=100)


def session():
    with SessionLocal() as db:
        yield db


DB = Annotated[Session, Depends(session)]


def token_for(user: User) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {"sub": user.id, "iat": now, "exp": now + timedelta(days=7)},
        JWT_SECRET, algorithm="HS256",
    )


def subject(auth: Annotated[HTTPAuthorizationCredentials | None, Depends(security)]) -> str:
    if auth is not None:
        try:
            return jwt.decode(
                auth.credentials, JWT_SECRET, algorithms=["HS256"],
                options={"require": ["sub", "exp"]},
            )["sub"]
        except jwt.InvalidTokenError:
            pass
    raise HTTPException(401, "Invalid or expired token", headers={"WWW-Authenticate": "Bearer"})


Subject = Annotated[str, Depends(subject)]


def current_user(uid: Subject, db: DB) -> User:
    user = db.get(User, uid)
    if not user:
        raise HTTPException(401, "Unknown user")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def study_day() -> date:
    return datetime.now(MOSCOW).date()


def profile(user: User, db: Session) -> dict:
    completed = db.scalars(
        select(Completion).where(Completion.user_id == user.id).order_by(Completion.id)
    ).all()
    ids = [c.lesson_id for c in completed]
    return {
        "id": user.id, "email": user.email, "name": user.name, "isVerified": user.is_verified,
        "points": user.points, "level": user.points // 100 + 1,
        "today": study_day().isoformat(),
        # Firestore stored the streak as of the last study day. A gap resets
        # the count when the learner next submits a lesson.
        "currentStreak": user.current_streak, "bestStreak": user.best_streak,
        "lastStudyDate": user.last_study_date.isoformat() if user.last_study_date else None,
        "completed": ids, "completedLessons": ids,
        "lessonCompletionDates": {c.lesson_id: c.completed_on.isoformat()
                                  for c in completed if c.completed_on is not None},
        "achievements": user.achievements,
    }


@app.get("/health")
def health(db: DB):
    try:
        db.execute(select(Course.id).limit(1))
    except SQLAlchemyError:
        raise HTTPException(503, "Database unavailable") from None
    return {"status": "ok", "database": db.get_bind().dialect.name}


@app.post("/auth/register", status_code=201)
def register(body: Registration, db: DB):
    email = str(body.email).lower()
    user = User(email=email, password_hash=pw.hash(body.password), name=body.name or email.split("@")[0])
    db.add(user)
    try:
        if body.demoProgress:
            db.flush()
            apply_progress(db, user, example)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Email already registered") from None
    return {"token": token_for(user), "user": profile(user, db)}


@app.post("/auth/login")
def login(body: Credentials, db: DB):
    user = db.scalar(select(User).where(User.email == str(body.email).lower()))
    if not user or not pw.verify(body.password, user.password_hash):
        raise HTTPException(401, "Invalid credentials")
    return {"token": token_for(user), "user": profile(user, db)}


@app.get("/me")
def get_me(user: CurrentUser, db: DB):
    return profile(user, db)


@app.patch("/me")
def rename(body: Rename, user: CurrentUser, db: DB):
    user.name = body.name
    db.commit()
    return profile(user, db)


def course_data(course: Course) -> dict:
    return {
        "id": course.id, "title": course.title, "category": course.category,
        "description": descriptions.get(course.id, ""), "contentUrl": course.id,
    }


def lesson_data(lesson: Lesson) -> dict:
    return {
        "id": lesson.id, "title": lesson.title, "content": lesson.content,
        "questions": lesson.questions,
    }


@app.get("/courses")
def courses(user: CurrentUser, db: DB):
    rows = db.execute(
        select(Course, func.count(Lesson.id), func.count(Completion.id))
        .join(Lesson, Lesson.course_id == Course.id)
        .outerjoin(Completion, (Completion.lesson_id == Lesson.id) & (Completion.user_id == user.id))
        .where(Course.id.in_(course_order), Lesson.id.in_(active_lessons))
        .group_by(Course.id).order_by(case(course_order, value=Course.id))
    )
    return [{**course_data(c), "lessonCount": n, "completedCount": k} for c, n, k in rows]


@app.get("/courses/{course_id}/lessons")
def lessons(course_id: str, user: CurrentUser, db: DB):
    if course_id not in course_order:
        raise HTTPException(404, "Course not found")
    rows = db.scalars(select(Lesson).where(
        Lesson.course_id == course_id, Lesson.id.in_(active_lessons)
    ).order_by(Lesson.position))
    return [lesson_data(lesson) for lesson in rows]


@app.get("/me/plan")
def plan(user: CurrentUser, db: DB):
    query = select(Lesson).options(joinedload(Lesson.course)).outerjoin(
        Completion, (Completion.lesson_id == Lesson.id) & (Completion.user_id == user.id)
    ).where(Lesson.id.in_(active_lessons)).order_by(
        case(course_order, value=Lesson.course_id), Lesson.position
    )
    new = db.scalar(query.where(Completion.id.is_(None)).limit(1))
    today = study_day()
    eligible = Completion.completed_on < today
    if user.last_study_date and user.last_study_date < today:
        eligible = eligible | Completion.completed_on.is_(None)
    review = db.scalar(query.where(Completion.id.is_not(None), eligible).limit(1))

    def pack(lesson):
        if lesson is None:
            return None
        return {"course": course_data(lesson.course), "lesson": lesson_data(lesson)}

    if review:
        status = "Готово к повторению"
    elif user.points:
        status = "Повторение станет доступно завтра"
    else:
        status = "Сначала пройдите хотя бы один урок"
    return {"new": pack(new), "review": pack(review), "reviewStatusText": status}


def badges_for(user: User, count: int) -> list[str]:
    result = list(user.achievements or [])
    for name, earned in (
        ("first_lesson", count >= 1), ("five_lessons", count >= 5),
        ("streak_3", user.best_streak >= 3), ("points_100", user.points >= 100),
    ):
        if earned and name not in result:
            result.append(name)
    return result


@app.post("/me/completions")
def complete(body: CompletionInput, uid: Subject, db: DB):
    # Lock before reading points so simultaneous submissions cannot grant duplicate credit.
    if db.get_bind().dialect.name == "sqlite":
        db.execute(text("BEGIN IMMEDIATE"))
    user = db.get(User, uid, with_for_update=True)
    if user is None:
        raise HTTPException(401, "Unknown user")
    lesson_id = legacy_ids.get(body.lessonId, body.lessonId)
    if lesson_id not in active_lessons:
        raise HTTPException(404, "Lesson not found")

    today = study_day()
    existing = db.scalar(select(Completion).where(
        Completion.user_id == uid, Completion.lesson_id == lesson_id,
    ))
    if existing:
        existing.completed_on = today
    else:
        db.add(Completion(user_id=uid, lesson_id=lesson_id, completed_on=today))
        user.points += 10
    if user.last_study_date != today:
        consecutive = user.last_study_date == today - timedelta(days=1)
        user.current_streak = user.current_streak + 1 if consecutive else 1
        user.last_study_date = today
    user.best_streak = max(user.best_streak, user.current_streak)
    db.flush()

    count = db.scalar(select(func.count(Completion.id)).where(Completion.user_id == uid))
    user.achievements = badges_for(user, count)
    result = profile(user, db)
    db.commit()
    return result

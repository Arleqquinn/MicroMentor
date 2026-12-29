"""Run 'python -m pytest' in backend/. Optionally set TEST_DATABASE_URL to
a PostgreSQL test database (postgresql+psycopg://...) with CREATE SCHEMA rights.
"""
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.schema import CreateSchema, DropSchema

# Import without depending on the developer's credentials or database settings.
with patch.dict(os.environ, {"DB_HOST": "", "DATABASE_URL": "", "JWT_SECRET": ""}):
    from app import main


@pytest.fixture()
def client(tmp_path, monkeypatch):
    url = os.getenv("TEST_DATABASE_URL")
    if url:
        assert url.startswith("postgresql+psycopg://")
        schema = "test_" + uuid4().hex
        engine = create_engine(url, connect_args={"options": "-csearch_path=" + schema})
        with engine.begin() as conn:
            conn.execute(CreateSchema(schema))
    else:
        engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'test.db'}")
    monkeypatch.setattr(main, "engine", engine)
    monkeypatch.setattr(main, "SessionLocal", sessionmaker(bind=engine))
    try:
        with TestClient(main.app) as c:
            yield c
    finally:
        if url:
            with engine.begin() as conn:
                conn.execute(DropSchema(schema, cascade=True))
        engine.dispose()


def credentials(email="student@example.com"):
    return {"email": email, "password": "password123"}


def register(client, email="student@example.com", **extra):
    result = client.post("/auth/register", json={**credentials(email), **extra})
    assert result.status_code == 201, result.text
    return {"Authorization": "Bearer " + result.json()["token"]}


def complete(client, headers, lesson_id="sql_lesson_01"):
    result = client.post("/me/completions", headers=headers, json={"lessonId": lesson_id})
    assert result.status_code == 200, result.text
    return result.json()


def test_login_names_and_isolation(client):
    assert client.get("/health").json() == {"status": "ok", "database": main.engine.dialect.name}
    assert client.get("/me").status_code == 401
    assert client.get("/courses", headers={"Authorization": "Bearer invalid"}).status_code == 401
    auth = register(client, name="  Дмитрий  ")
    assert client.get("/me", headers=auth).json()["name"] == "Дмитрий"
    assert client.post("/auth/register", json=credentials("STUDENT@example.com")).status_code == 409
    assert client.post("/auth/login", json={**credentials(), "password": "wrongpassword"}).status_code == 401
    assert client.patch("/me", headers=auth, json={"name": "  "}).status_code == 422
    assert client.patch("/me", headers=auth, json={"name": "Мария"}).status_code == 200
    assert client.post("/auth/login", json=credentials()).json()["user"]["name"] == "Мария"
    assert client.get("/courses/missing/lessons", headers=auth).status_code == 404
    assert client.post("/me/completions", headers=auth, json={"lessonId": "missing"}).status_code == 404
    assert complete(client, auth)["points"] == 10
    other = register(client, "other@example.com")
    profile = client.get("/me", headers=other).json()
    assert profile["name"] == "other" and profile["points"] == 0 and profile["completed"] == []


def test_catalog_progress_and_restart(client):
    auth = register(client)
    catalog = client.get("/courses", headers=auth).json()
    ids = []
    for course in catalog:
        lessons = client.get(f"/courses/{course['id']}/lessons", headers=auth).json()
        assert course["lessonCount"] == len(lessons)
        for lesson in lessons:
            ids.append(lesson["id"])
            assert lesson["questions"]
            for q in lesson["questions"]:
                assert 0 <= q["correctIndex"] < len(q["answers"])
    assert [row["id"] for row in catalog] == ["sql", "py", "eng", "de"]
    assert ids[0] == "sql_lesson_01" and len(ids) == len(set(ids)) >= 10
    for n, lesson_id in enumerate(ids, start=1):
        plan = client.get("/me/plan", headers=auth).json()
        assert plan["new"]["lesson"]["id"] == lesson_id and plan["review"] is None
        profile = complete(client, auth, lesson_id)
        assert profile["points"] == 10 * n and profile["currentStreak"] == 1
        assert profile["level"] == 1 + n // 10
        assert ("five_lessons" in profile["achievements"]) == (n >= 5)
        assert ("points_100" in profile["achievements"]) == (n >= 10)
    assert client.get("/me/plan", headers=auth).json()["new"] is None
    catalog = client.get("/courses", headers=auth).json()
    assert all(row["completedCount"] == row["lessonCount"] for row in catalog)
    main.bootstrap()
    assert client.get("/me", headers=auth).json() == profile
    assert client.get("/courses", headers=auth).json() == catalog


def test_review_dates_and_streak(client, monkeypatch):
    day = date(2026, 2, 28)
    monkeypatch.setattr(main, "study_day", lambda: day)
    auth = register(client)
    for n in (1, 2, 3):
        if n > 1:
            review = client.get("/me/plan", headers=auth).json()["review"]
            assert review["lesson"]["id"] == "sql_lesson_01"
        profile = complete(client, auth)
        assert profile["currentStreak"] == n and profile["points"] == 10
        assert profile["lessonCompletionDates"] == {"sql_lesson_01": day.isoformat()}
        assert client.get("/me/plan", headers=auth).json()["review"] is None
        day += timedelta(days=1)
    day += timedelta(days=1)
    assert client.get("/me", headers=auth).json()["currentStreak"] == 3
    after_gap = complete(client, auth)
    assert after_gap["currentStreak"] == 1 and after_gap["bestStreak"] == 3
    assert after_gap["achievements"] == ["first_lesson", "streak_3"]


def test_concurrent_submissions(client):
    auth = register(client)
    ids = ["sql_lesson_01", "sql_lesson_02"] * 4
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda key: complete(client, auth, key), ids))
    profile = client.get("/me", headers=auth).json()
    assert sorted(profile["completed"]) == sorted(set(ids))
    assert profile["points"] == 20 and profile["currentStreak"] == 1


def test_original_profile_and_daily_plan(client, monkeypatch):
    monkeypatch.setattr(main, "study_day", lambda: date(2026, 12, 23))
    auth = register(client, demoProgress=True)
    me = client.get("/me", headers=auth).json()
    assert me["completed"] == me["completedLessons"] == main.example["completedLessons"]
    assert len(me["lessonCompletionDates"]) == 7
    assert me["lastStudyDate"] == "2026-06-28"
    assert (me["points"], me["level"], me["currentStreak"], me["bestStreak"]) == (80, 1, 1, 2)
    assert me["achievements"] == ["first_lesson", "five_lessons"]
    assert client.post("/auth/login", json=credentials()).json()["user"] == me
    courses = client.get("/courses", headers=auth).json()
    assert [c["completedCount"] for c in courses] == [3, 3, 1, 1]
    assert [c["title"] for c in courses] == [
        "Основы SQL", "Python для начинающих",
        "Английский для начинающих", "Немецкий для начинающих",
    ]
    first = client.get("/me/plan", headers=auth).json()
    assert first["new"]["lesson"]["id"] == "sql_lesson_04"
    assert first["review"]["lesson"]["id"] == "sql_lesson_01"
    assert complete(client, auth, "sql_lesson_01")["points"] == 80
    assert client.get("/me/plan", headers=auth).json()["review"]["lesson"]["id"] == "sql_lesson_02"
    assert complete(client, auth, "sql_lesson_04")["points"] == 90
    result = complete(client, auth, "sql_lesson_05")
    assert (result["points"], result["level"], result["currentStreak"]) == (100, 2, 1)
    assert "points_100" in result["achievements"]
    assert client.get("/me/plan", headers=auth).json()["new"]["lesson"]["id"] == "py_lesson_04"
    other = register(client, "clean@example.com")
    assert all(c["completedCount"] == 0 for c in client.get("/courses", headers=other).json())
    main.bootstrap()
    assert client.get("/me", headers=auth).json() == result


def test_upgrade_existing_volume(client):
    auth = register(client)
    user_id = client.get("/me", headers=auth).json()["id"]
    with main.SessionLocal.begin() as db:
        db.add(main.Course(id="python", title="Основы Python", category="Программирование"))
        db.flush()
        db.add(main.Lesson(id="python-1", course_id="python", title="Переменные",
                           content="Legacy", position=0, questions=[]))
        db.flush()
        db.add(main.Completion(user_id=user_id, lesson_id="python-1", completed_on=date(2026, 1, 1)))
        db.get(main.User, user_id).points = 10
    main.bootstrap()
    main.bootstrap()
    assert client.get("/courses/python/lessons", headers=auth).status_code == 404
    assert client.get("/me", headers=auth).json()["completed"] == ["py_lesson_01"]
    assert complete(client, auth, "python-1")["points"] == 10
    assert complete(client, auth, "py_lesson_01")["points"] == 10

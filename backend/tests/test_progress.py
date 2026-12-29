import io
import json
import sys
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import select

from app import progress
from test_api import client, complete, main, register


def sample():
    return json.loads(Path(progress.__file__).with_name("sample-progress.json").read_text("utf-8"))


def load(document):
    with main.SessionLocal.begin() as db:
        user = db.scalar(select(main.User).where(main.User.email == "student@example.com"))
        progress.apply_progress(db, user, document)


def test_sample_keeps_history_and_local_identity(client, monkeypatch):
    monkeypatch.setattr(main, "study_day", lambda: date(2026, 6, 28))
    auth = register(client, name="Мой профиль")
    second = register(client, "other@example.com")
    data = sample()
    load({**data, "name": "Changed", "email": "other@example.com", "isVerified": True})
    me = client.get("/me", headers=auth).json()
    assert me["email"] == "student@example.com" and me["name"] == "Мой профиль"
    assert me["isVerified"] is False
    assert me["completed"] == data["completedLessons"]
    assert me["lessonCompletionDates"].get("py_lesson_01") is None
    assert me["lessonCompletionDates"]["py_lesson_03"] == "2026-06-28"
    for key in ("points", "level", "currentStreak", "bestStreak", "achievements"):
        assert me[key] == data[key]
    assert client.get("/me", headers=second).json()["points"] == 0

    with pytest.raises(ValueError, match="без прогресса"):
        load(data)
    monkeypatch.setattr(main, "study_day", lambda: date(2026, 6, 29))
    repeated = complete(client, auth, "py_lesson_01")
    assert repeated["points"] == 80 and repeated["currentStreak"] == 2
    assert repeated["lessonCompletionDates"]["py_lesson_01"] == "2026-06-29"
    assert complete(client, auth, "sql_lesson_04")["points"] == 90


def test_rest_and_utc_to_moscow(client, monkeypatch):
    monkeypatch.setattr(main, "study_day", lambda: date(2026, 6, 28))
    auth = register(client)
    stamp = {"timestampValue": "2026-06-27T21:00:00.000Z"}
    load({"fields": {
        "completedLessons": {"arrayValue": {"values": [
            {"stringValue": "sql_lesson_01"}, {"stringValue": "py_lesson_02"},
        ]}},
        "lastStudyDate": stamp,
        "lessonCompletionDates": {"mapValue": {"fields": {"sql_lesson_01": stamp}}},
        "lessonCompletionDates.py_lesson_02": {"timestampValue": "2026-05-01T14:00:00Z"},
        "points": {"integerValue": "20"},
        "level": {"integerValue": "1"},
        "achievements": {"arrayValue": {}},
        "isVerified": {"booleanValue": True},
    }})
    me = client.get("/me", headers=auth).json()
    assert me["points"] == 20 and me["achievements"] == ["first_lesson"]
    assert me["lessonCompletionDates"] == {
        "sql_lesson_01": "2026-06-28", "py_lesson_02": "2026-05-01",
    }
    assert me["isVerified"] is False


def test_invalid_document_never_changes_account(client, monkeypatch):
    monkeypatch.setattr(main, "study_day", lambda: date(2026, 6, 28))
    auth = register(client)
    before = client.get("/me", headers=auth).json()
    for invalid in [
        {"completedLessons": ["unknown"]},
        {"completedLessons": ["de_lesson_01", "de_lesson_01"]},
        {"lessonCompletionDates": {"de_lesson_01": "2026-06-27"}},
        {"lastStudyDate": "2026-01-01"},
        {"lastStudyDate": "2027-01-01"},
        {"lastStudyDate": "not a date"},
        {"points": 810},
        {"bestStreak": False},
        {"level": 100},
        {"currentStreak": 3},
        {"achievements": ["streak_3"]},
        {"fields": {"points": {"integerValue": "not a number"}}},
    ]:
        with pytest.raises(ValueError):
            load({**sample(), **invalid})
    assert client.get("/me", headers=auth).json() == before


def test_cli_selects_existing_local_profile(client, monkeypatch):
    auth = register(client)
    day = date(2026, 6, 28)
    monkeypatch.setattr(main, "study_day", lambda: day)
    data = {
        "completedLessons": ["sql_lesson_01"],
        "lessonCompletionDates": {"sql_lesson_01": {"_seconds": 1782594000}},
    }
    monkeypatch.setattr(sys, "argv", ["app.progress", "--email", "STUDENT@example.com"])
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(data)))
    progress.main()
    me = client.get("/me", headers=auth).json()
    assert me["lessonCompletionDates"] == {"sql_lesson_01": "2026-06-28"}

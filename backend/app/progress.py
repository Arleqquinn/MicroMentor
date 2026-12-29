"""Import one Firestore progress document into an empty local profile.

docker compose exec -T api python -m app.progress --email student@example.org < user.json
"""
import argparse
import json
import sys
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError


# Firestore timestamps describe a point in time. The original user studied in UTC+3.
MOSCOW = timezone(timedelta(hours=3))
FIELDS = {
    "completedLessons", "lessonCompletionDates", "lastStudyDate", "currentStreak",
    "bestStreak", "points", "level", "achievements",
}
DATE_PREFIX = "lessonCompletionDates."


def _decode(value):
    """Decode only the Firestore REST value types used in a learner's progress."""
    if isinstance(value, dict) and len(value) == 1:
        kind, raw = next(iter(value.items()))
        if kind in {"timestampValue", "stringValue"} and isinstance(raw, str):
            return raw
        if kind == "integerValue" and isinstance(raw, str) and raw.isdecimal():
            return int(raw)
        if kind == "nullValue" and raw is None:
            return None
        if kind == "arrayValue" and isinstance(raw, dict):
            items = raw.get("values", [])
            if isinstance(items, list):
                return [_decode(v) for v in items]
        if kind == "mapValue" and isinstance(raw, dict):
            items = raw.get("fields", {})
            if isinstance(items, dict):
                return {k: _decode(v) for k, v in items.items()}
    raise ValueError("Неверный формат значения в fields Firestore.")


def _date(value):
    if value is None:
        return None
    try:
        if isinstance(value, str):
            stamp = datetime.fromisoformat(value)
            return stamp.astimezone(MOSCOW).date() if stamp.tzinfo else stamp.date()
        if isinstance(value, dict):
            seconds = value.get("seconds", value.get("_seconds"))
            if type(seconds) is int:
                return datetime.fromtimestamp(seconds, MOSCOW).date()
    except (ValueError, OverflowError, OSError):
        pass
    raise ValueError("Ожидается дата ISO 8601 или метка времени Firestore.")


def _dates(data, completed):
    nested = data.get("lessonCompletionDates", {})
    if not isinstance(nested, dict):
        raise ValueError("lessonCompletionDates должен быть объектом.")
    dates = {k: _date(v) for k, v in nested.items()}
    # The original set(..., merge: true) can create literal keys containing a dot.
    for key, value in data.items():
        if key.startswith(DATE_PREFIX):
            lesson = key[len(DATE_PREFIX):]
            day = _date(value)
            if lesson in dates and dates[lesson] != day:
                raise ValueError("Две разные даты для одного урока.")
            dates[lesson] = day
    if dates.keys() - set(completed):
        raise ValueError("Дата указана для урока вне completedLessons.")
    latest = max((day for day in dates.values() if day), default=None)
    last = _date(data.get("lastStudyDate")) or latest
    if latest and last < latest:
        raise ValueError("lastStudyDate раньше даты пройденного урока.")
    return dates, last


def _strings(items, field):
    if not isinstance(items, list) or not all(isinstance(s, str) and s for s in items):
        raise ValueError(f"{field} должен быть массивом строк.")
    if len(items) != len(set(items)):
        raise ValueError(f"Повторяющиеся значения в {field}.")
    return items


def apply_progress(db, user, document):
    """Validate first, then stage progress in the caller's transaction. Never import identity."""
    from .main import Completion, User, active_lessons, badges_for, study_day

    if not isinstance(document, dict) or not isinstance(document.get("fields", {}), dict):
        raise ValueError("Ожидается один JSON-документ пользователя.")
    data = document
    if "fields" in document:
        data = {
            k: _decode(v) for k, v in document["fields"].items()
            if k in FIELDS or k.startswith(DATE_PREFIX)
        }

    completed = _strings(data.get("completedLessons"), "completedLessons")
    if set(completed) - active_lessons:
        raise ValueError("В completedLessons есть уроки, которых нет в локальном каталоге.")
    dates, last = _dates(data, completed)
    if last and (not completed or last > study_day()):
        raise ValueError("Проверьте дату последнего занятия и список уроков.")

    for key in ("points", "level", "currentStreak", "bestStreak"):
        if key in data and (type(data[key]) is not int or not 0 <= data[key] < 2**31):
            raise ValueError(f"Недопустимое число в поле {key}.")
    points = 10 * len(completed)
    level = points // 100 + 1
    if data.get("points", points) != points or data.get("level", level) != level:
        raise ValueError("Баллы или уровень не соответствуют числу пройденных уроков.")
    current = data.get("currentStreak", int(last is not None))
    best = data.get("bestStreak", current)
    if current > best or (current and not last) or (best and not completed):
        raise ValueError("Проверьте currentStreak, bestStreak и lastStudyDate.")
    earned = badges_for(User(points=points, best_streak=best, achievements=[]), len(completed))
    badges = _strings(data.get("achievements", []), "achievements")
    if set(badges) - set(earned):
        raise ValueError("Достижения не соответствуют прогрессу.")

    db.flush()
    db.refresh(user, with_for_update=True)
    has_lessons = db.scalar(select(Completion.id).where(Completion.user_id == user.id).limit(1))
    if (has_lessons or user.points or user.last_study_date or user.achievements
            or user.current_streak or user.best_streak):
        raise ValueError("Импорт доступен только для профиля без прогресса.")

    user.points, user.last_study_date = points, last
    user.current_streak, user.best_streak = current, best
    user.achievements = badges + [badge for badge in earned if badge not in badges]
    # A missing timestamp is unknown. It must not turn into today's date.
    db.add_all(
        Completion(user_id=user.id, lesson_id=lesson, completed_on=dates.get(lesson))
        for lesson in completed
    )
    db.flush()


def main():
    from .main import SessionLocal, User

    parser = argparse.ArgumentParser(description="Импорт прогресса одного пользователя из stdin")
    parser.add_argument("--email", required=True, help="Email существующего локального аккаунта")
    args = parser.parse_args()
    try:
        document = json.load(sys.stdin)
        with SessionLocal.begin() as db:
            if db.get_bind().dialect.name == "sqlite":
                db.execute(text("BEGIN IMMEDIATE"))
            user = db.scalar(select(User).where(User.email == args.email.strip().lower()))
            if user is None:
                raise ValueError("Локальный профиль не найден. Сначала зарегистрируйте аккаунт.")
            apply_progress(db, user, document)
            points = user.points
    except (json.JSONDecodeError, UnicodeDecodeError, RecursionError):
        parser.error("Не удалось прочитать JSON. Проверьте формат документа и кодировку UTF-8.")
    except ValueError as exc:
        parser.error(str(exc))
    except SQLAlchemyError:
        parser.error("Не удалось записать прогресс. Проверьте базу данных и запуск API.")
    print(f"Импорт завершён. Уроков — {points // 10}, баллов — {points}.")


if __name__ == "__main__":
    main()

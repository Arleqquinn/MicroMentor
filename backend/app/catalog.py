"""Read bundled material or selected, locally exported JSONBin records."""
import json
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, Field, StrictInt, StringConstraints, TypeAdapter

Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class Question(BaseModel):
    question: Label
    answers: list[Label] = Field(min_length=2)
    correctIndex: StrictInt


class Lesson(BaseModel):
    id: Label = Field(max_length=100)
    title: Label = Field(max_length=250)
    content: Label
    questions: list[Question] = Field(min_length=1)


def read_lessons(path: Path, course_id: str, required: set[str]) -> list[dict]:
    try:
        doc = json.loads(path.read_text(encoding="utf-8-sig"))
        if isinstance(doc, dict):
            doc = doc.get("record")
        lessons = TypeAdapter(list[Lesson]).validate_python(doc)
    except (OSError, ValueError):
        # Do not log any content from a private export.
        raise ValueError(f"{path.name} — ожидается массив уроков JSONBin или объект с полем record") from None
    ids = {lesson.id for lesson in lessons}
    if not lessons or len(ids) != len(lessons) or not required <= ids:
        raise ValueError(f"{path.name} — повторяются ID или отсутствуют уроки из профиля")
    for item in lessons:
        if not item.id.startswith(f"{course_id}_lesson_"):
            raise ValueError(f"{path.name} — неверный префикс идентификатора урока")
        for q in item.questions:
            if not 0 <= q.correctIndex < len(q.answers) or len(set(q.answers)) != len(q.answers):
                raise ValueError(f"{path.name} — проверьте correctIndex и варианты ответа")
    return [lesson.model_dump() for lesson in lessons]


def load_catalog(directory: Path | None, completed: list[str]) -> list[dict]:
    catalog = json.loads(Path(__file__).with_name("courses.json").read_text(encoding="utf-8"))
    if directory is not None:
        for course in catalog:
            code = course["id"]
            source = directory / f"{code}.json"
            if source.is_file():
                required = {key for key in completed if key.startswith(code + "_")}
                course["lessons"] = read_lessons(source, code, required)
    return catalog

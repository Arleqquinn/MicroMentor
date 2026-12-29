import json

import pytest

from app.catalog import load_catalog


def test_local_jsonbin_export_with_or_without_metadata(tmp_path):
    original = load_catalog(None, [])
    lessons = original[0]["lessons"]
    lessons[0]["title"] = "Новый заголовок"
    source = tmp_path / "sql.json"
    for payload in [lessons, {"record": lessons, "metadata": {"private": True}}]:
        source.write_text(json.dumps(payload))
        result = load_catalog(tmp_path, ["sql_lesson_01"])
        assert result[0]["lessons"] == lessons
        assert result[1:] == original[1:]


def test_reject_bad_exports(tmp_path):
    lessons = load_catalog(None, [])[0]["lessons"]
    file = tmp_path / "sql.json"
    for payload in ([], {}, lessons[1:], lessons + lessons, [None]):
        file.write_text(json.dumps(payload))
        with pytest.raises(ValueError):
            load_catalog(tmp_path, ["sql_lesson_01"])
    lessons[0]["questions"][0]["correctIndex"] = -1
    file.write_text(json.dumps(lessons))
    with pytest.raises(ValueError):
        load_catalog(tmp_path, [])

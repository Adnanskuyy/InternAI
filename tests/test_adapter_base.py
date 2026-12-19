import json
import re

import pytest

from app.adapters.base import RawSourceError, load_json, parse_optional


def test_load_json_returns_list(tmp_path):
    p = tmp_path / "ok.json"
    p.write_text(json.dumps([{"a": 1}]), encoding="utf-8")
    assert load_json(p) == [{"a": 1}]


def test_load_json_rejects_non_list_root(tmp_path):
    p = tmp_path / "bad.json"
    p.write_text(json.dumps({"a": 1}), encoding="utf-8")
    with pytest.raises(RawSourceError):
        load_json(p)


def test_load_json_rejects_malformed_json(tmp_path):
    p = tmp_path / "broken.json"
    p.write_text("{not json", encoding="utf-8")
    with pytest.raises(RawSourceError):
        load_json(p)


def test_load_json_wraps_undecodable_bytes(tmp_path):
    p = tmp_path / "latin1.json"
    p.write_bytes(b'["caf\xe9"]')
    with pytest.raises(RawSourceError):
        load_json(p)


def test_load_json_wraps_missing_file_oserror(tmp_path):
    with pytest.raises(RawSourceError):
        load_json(tmp_path / "nope.json")


def test_parse_optional_match():
    m = re.compile(r"Sahih al-Bukhari\s+(\d+)([a-z]?)")
    assert parse_optional(m, "Sahih al-Bukhari 690b stuff", (1, 2)) == ("690", "b")


def test_parse_optional_no_match_returns_none():
    m = re.compile(r"zzz(\d+)")
    assert parse_optional(m, "nothing here") is None


def test_parse_optional_int_group_returns_str():
    m = re.compile(r"Book\s+(\d+),\s*Hadith\s+(\d+)")
    assert parse_optional(m, "Book 89, Hadith 16", 2) == "16"

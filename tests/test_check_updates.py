"""The monthly check: what counts as new, and what silence means. No network."""
import gzip

import check_updates as cu
import fetch_trains as ft
import pytest
import requests


class Reply:
    def __init__(self, status, content=b"{}"):
        self.status_code, self.content = status, content


@pytest.fixture(autouse=True)
def sandbox(tmp_path, monkeypatch):
    monkeypatch.setattr(ft, "RAW", tmp_path)
    monkeypatch.setattr(cu, "LOG", tmp_path / "updates.log")
    monkeypatch.setattr(cu.time, "sleep", lambda s: None)
    (tmp_path / "mfn").mkdir()


def entry(reporter, year, partners, group=False):
    return {"reporter": reporter, "year": year, "partners": partners, "is_group": group}


def test_a_new_year_and_a_new_partner_both_count_as_new():
    old = [entry("840", 2021, ["000", "124"])]
    new = [entry("840", 2021, ["000", "124", "484"]), entry("036", 2022, ["000"]), entry("G1", 2022, ["000"], True)]
    assert cu.compare(old, new) == [("036", 2022), ("840", 2021)]
    assert cu.compare(new, new) == []


def test_recent_years_are_asked_again_despite_a_stored_no_records():
    ft.path_for("mfn", "840", "000", 2023).write_bytes(b"x")
    (ft.RAW / "mfn" / "840_000_2024.none").write_text("no records")
    assert cu.recent_calls({"840"}, 2026) == [("840", 2024), ("840", 2025), ("840", 2026)]


def test_new_data_replaces_the_stored_no_records(monkeypatch):
    none = ft.RAW / "mfn" / "840_000_2024.none"
    none.write_text("no records")
    monkeypatch.setattr(cu.requests, "get", lambda *a, **k: Reply(200, b"data"))
    assert cu.ask(("840", 2024)) == "new" and not none.exists()
    assert gzip.decompress(ft.path_for("mfn", "840", "000", 2024).read_bytes()) == b"data"


def test_silence_is_not_no_data(monkeypatch):
    def timeout(*a, **k):
        raise requests.Timeout
    monkeypatch.setattr(cu.requests, "get", timeout)
    assert cu.ask(("840", 2024)) == "no answer"
    monkeypatch.setattr(cu.requests, "get", lambda *a, **k: Reply(503))
    assert cu.ask(("840", 2024)) == "no answer"
    monkeypatch.setattr(cu.requests, "get", lambda *a, **k: Reply(404))
    assert cu.ask(("840", 2024)) == "none"


def test_a_broken_list_does_not_replace_the_good_one(monkeypatch):
    path = ft.RAW / "availability.xml"
    path.write_text("good", encoding="utf-8")
    monkeypatch.setattr(ft, "AVAIL", path)
    monkeypatch.setattr(ft, "availability", lambda: [entry("840", 2021, ["000"])])
    reply = Reply(200, b"<html>error</html>")
    reply.raise_for_status = lambda: None
    monkeypatch.setattr(cu.requests, "get", lambda *a, **k: reply)
    import datetime as dt
    assert cu.update_list(dt.date(2027, 1, 5), dry_run=False) is None
    assert path.read_text(encoding="utf-8") == "good"

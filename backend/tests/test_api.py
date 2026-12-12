"""API integration tests using FastAPI's TestClient."""
from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app

client = TestClient(app)

DATASET = "dataset_base"


def wait_for_run(run_id: str, timeout: float = 120.0) -> dict:
    started = time.time()
    while time.time() - started < timeout:
        payload = client.get(f"/api/runs/{run_id}").json()
        if payload["status"] in ("done", "error"):
            return payload
        time.sleep(0.2)
    raise AssertionError(f"run {run_id} did not finish in time")


def test_health() -> None:
    assert client.get("/api/health").json() == {"status": "ok"}


def test_datasets_and_validation() -> None:
    datasets = client.get("/api/datasets").json()
    assert any(d["name"] == DATASET for d in datasets)

    report = client.get(f"/api/datasets/{DATASET}/validate").json()
    assert report["errors"] == []
    detail = client.get(f"/api/datasets/{DATASET}").json()
    assert report["counts"]["offerings"] == detail["counts"]["offerings"]
    assert report["counts"]["sessions"] > 0

    assert len(detail["sections"]) == 16
    assert len(detail["teachers"]) == 44
    assert len(detail["rooms"]) == 19
    assert len(detail["slots"]) == 38


@pytest.fixture(scope="module")
def solved_run() -> str:
    response = client.post("/api/runs", json={
        "dataset_name": DATASET,
        "solver": "sa",
        "seed": 0,
        "params": {"iterations": 300, "time_limit_s": 60},
    })
    assert response.status_code == 200, response.text
    run_id = response.json()["run_id"]
    status = wait_for_run(run_id)
    assert status["status"] == "done", status
    assert status["best_hard"] is not None
    return run_id


def test_timetable_and_export(solved_run: str) -> None:
    timetable = client.get(f"/api/runs/{solved_run}/timetable").json()
    assert timetable["entries"]
    entry = timetable["entries"][0]
    for key in ("session_id", "day", "period", "course_code", "teacher_name",
                "section_name", "room_name", "slots"):
        assert key in entry

    export = client.get(f"/api/runs/{solved_run}/export.csv")
    assert export.status_code == 200
    assert export.headers["content-type"].startswith("text/csv")
    assert len(export.text.splitlines()) == len(timetable["entries"]) + 1  # header + sessions


def test_convergence(solved_run: str) -> None:
    history = client.get(f"/api/runs/{solved_run}/convergence").json()["history"]
    assert history
    assert {"iteration", "hard", "best_soft"} <= history[0].keys()


def test_edit_returns_violations(solved_run: str) -> None:
    entry = client.get(f"/api/runs/{solved_run}/timetable").json()["entries"][0]
    response = client.post(f"/api/runs/{solved_run}/edit", json={
        "session_id": entry["session_id"],
        "slot_id": "MON-P1",
        "room_id": entry["room_id"],
        "teacher_id": entry["teacher_id"],
    })
    assert response.status_code == 200, response.text
    payload = response.json()
    assert {"ok", "hard", "soft", "violations"} <= payload.keys()
    assert isinstance(payload["violations"], list)


def test_explain(solved_run: str) -> None:
    entry = client.get(f"/api/runs/{solved_run}/timetable").json()["entries"][0]
    payload = client.get(f"/api/runs/{solved_run}/explain/{entry['session_id']}").json()
    assert payload["session_id"] == entry["session_id"]
    assert "reasons" in payload


def test_compare_runs(solved_run: str) -> None:
    response = client.post("/api/runs", json={
        "dataset_name": DATASET,
        "solver": "sa",
        "seed": 1,
        "params": {"iterations": 300, "time_limit_s": 60},
    })
    assert response.status_code == 200, response.text
    second_id = response.json()["run_id"]
    assert wait_for_run(second_id)["status"] == "done"

    comparison = client.post("/api/runs/compare", json={"run_ids": [solved_run, second_id]}).json()
    assert {r["run_id"] for r in comparison["runs"]} == {solved_run, second_id}
    assert comparison["best_run_id"] in {solved_run, second_id}
    for run in comparison["runs"]:
        assert {"solver", "seed", "hard", "soft", "runtime_s", "sessions"} <= run.keys()


def test_reschedule(solved_run: str) -> None:
    entries = client.get(f"/api/runs/{solved_run}/timetable").json()["entries"]
    theory = next(e for e in entries if e["length"] == 1)
    response = client.post(f"/api/runs/{solved_run}/reschedule", json={
        "unavailable": {theory["teacher_id"]: theory["slots"]},
        "time_limit_s": 5,
    })
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["run_id"]
    assert {"changed", "kept", "total"} <= payload["diff"].keys()

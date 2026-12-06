from datetime import datetime, timezone
from uuid import UUID
import json
import sqlite3
from contextlib import closing
from pathlib import Path
import os
import httpx
from fastapi import FastAPI, HTTPException
from analyze.checks import run_checks


app = FastAPI(title="Analyze")
STORE_URL = os.getenv("STORE_URL", "http://127.0.0.1:8001")
DB_PATH = Path("data/analyze.sqlite3")

def init_db():
    DB_PATH.parent.mkdir(exist_ok=True)
    with closing(sqlite3.connect(DB_PATH)) as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS reports (
                artifact_id TEXT PRIMARY KEY,
                assignment_id TEXT NOT NULL,
                checked_at TEXT NOT NULL,
                report_json TEXT NOT NULL
            )""")
        db.commit()

init_db()

@app.get("/health", include_in_schema=False)
def health():
    return {"status": "ok"}

def get_from_store(path):
    try:
        response = httpx.get(f"{STORE_URL}{path}", timeout=3)
    except httpx.TimeoutException:
        raise HTTPException(504, "Store не ответил вовремя")
    except httpx.RequestError:
        raise HTTPException(503, "Store недоступен")
    if response.status_code == 404:
        raise HTTPException(404, "Сдача не найдена")
    if not response.is_success:
        raise HTTPException(502, "Store вернул ошибку")
    return response

def find_report(artifact_id: UUID):
    with closing(sqlite3.connect(DB_PATH)) as db:
        row = db.execute("SELECT report_json FROM reports WHERE artifact_id = ?", (str(artifact_id),),).fetchone()
    if row is None:
        return None
    return json.loads(row[0])

@app.put("/reports/{artifact_id}")
def create_report(artifact_id: UUID):
    existing = find_report(artifact_id)
    if existing is not None:
        return existing
    path = f"/artifacts/{artifact_id}"
    submission = get_from_store(path).json()
    content = get_from_store(f"{path}/content").content
    checks = run_checks(submission["filename"], content)
    success = all(check["passed"] for check in checks)
    report = {
        "submission": submission,
        "status": "passed" if success else "failed",
        "success": success,
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "checks": checks,
    }
    with closing(sqlite3.connect(DB_PATH)) as db:
        db.execute("""
            INSERT INTO reports (artifact_id, assignment_id, checked_at, report_json)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(artifact_id) DO NOTHING
        """, (str(artifact_id), submission["assignment_id"], report["checked_at"], json.dumps(report, ensure_ascii=False),))
        db.commit()
    return find_report(artifact_id)

@app.get("/reports/{artifact_id}")
def get_report(artifact_id: UUID):
    report = find_report(artifact_id)
    if report is None:
        raise HTTPException(404, "Отчёт не найден")
    return report

@app.get("/assignments/{assignment_id}/reports")
def get_assignment_reports(assignment_id: str):
    with closing(sqlite3.connect(DB_PATH)) as db:
        rows = db.execute("""
            SELECT report_json
            FROM reports
            WHERE assignment_id = ?
            ORDER BY checked_at DESC, artifact_id DESC
            """, (assignment_id,),).fetchall()
    reports = [json.loads(row[0]) for row in rows]
    total = len(reports)
    passed = sum(1 for report in reports if report["success"])
    return {
        "assignment_id": assignment_id,
        "total": total,
        "passed": passed,
        "failed": total - passed,
        "reports": reports,
    }
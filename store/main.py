from fastapi import FastAPI, File, Form, HTTPException, Response, UploadFile
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
from shared.uploads import read_upload


app = FastAPI(title="Store")
DB_PATH = Path("data/store.sqlite3")

def init_db():
    DB_PATH.parent.mkdir(exist_ok=True)
    with closing(sqlite3.connect(DB_PATH)) as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS artifacts (
                id TEXT PRIMARY KEY,
                student TEXT,
                assignment_id TEXT,
                filename TEXT,
                size_bytes INTEGER,
                submitted_at TEXT,
                content BLOB
            )""")
        db.commit()

init_db()

@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}

@app.post("/artifacts", status_code=201)
def store_artifact(student: str = Form(), assignment_id: str = Form(), file: UploadFile = File(),):
    artifact_id = str(uuid4())
    filename, content = read_upload(file)
    submitted_at = datetime.now(timezone.utc).isoformat()
    with closing(sqlite3.connect(DB_PATH)) as db:
        db.execute("""
            INSERT INTO artifacts (
                id, student, assignment_id, filename, size_bytes, submitted_at, content
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (artifact_id, student, assignment_id, filename, len(content), submitted_at, content))
        db.commit()
    return {"id": artifact_id, "filename": filename, "size_bytes": len(content)}

@app.get("/artifacts/{artifact_id}/content")
def get_artifact_content(artifact_id: str):
    with closing(sqlite3.connect(DB_PATH)) as db:
        row = db.execute("SELECT content FROM artifacts WHERE id = ?", (artifact_id,),).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Файл не найден")
    return Response(content=row[0], media_type="application/octet-stream")

@app.get("/artifacts/{artifact_id}")
def get_artifact(artifact_id: str):
    with closing(sqlite3.connect(DB_PATH)) as db:
        db.row_factory = sqlite3.Row
        row = db.execute("""
            SELECT id, student, assignment_id, filename, size_bytes, submitted_at
            FROM artifacts
            WHERE id = ?
            """, (artifact_id,),).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Сдача не найдена")
    return dict(row)
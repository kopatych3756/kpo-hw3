import httpx
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from urllib.parse import quote
from uuid import UUID
from shared.uploads import read_upload
from pathlib import Path
import os
from fastapi.responses import FileResponse


app = FastAPI(title="Gateway")
STORE_URL = os.getenv("STORE_URL", "http://127.0.0.1:8001")
ANALYZE_URL = os.getenv("ANALYZE_URL", "http://127.0.0.1:8002")

def request_json(service, method, url, **kwargs):
    try:
        response = httpx.request(method, url, timeout=10, **kwargs)
    except httpx.TimeoutException:
        raise HTTPException(504, f"{service} не ответил вовремя")
    except httpx.RequestError:
        raise HTTPException(503, f"{service} недоступен")
    try:
        data = response.json()
    except ValueError:
        raise HTTPException(502, f"{service} вернул ответ в неожиданном формате")
    if response.is_success:
        return data
    if response.status_code in (404, 502, 503, 504):
        raise HTTPException(response.status_code, data.get("detail", f"{service} вернул ошибку"),)
    raise HTTPException(502, f"{service} вернул HTTP {response.status_code}")

@app.post("/submissions", status_code=201)
def submit(student: str = Form(), assignment_id: str = Form(), file: UploadFile = File(),):
    filename, content = read_upload(file)
    artifact = request_json(
        "Store",
        "POST",
        f"{STORE_URL}/artifacts",
        data={"student": student, "assignment_id": assignment_id},
        files={"file": (filename, content)},
    )

    artifact_id = artifact["id"]
    try:
        return request_json("Analyze", "PUT", f"{ANALYZE_URL}/reports/{artifact_id}")
    except HTTPException as error:
        raise HTTPException(error.status_code, detail={"message": error.detail, "submission_id": artifact_id},) from error

@app.get("/submissions/{submission_id}/report")
def get_report(submission_id: UUID):
    return request_json("Analyze", "GET", f"{ANALYZE_URL}/reports/{submission_id}")

@app.get("/assignments/{assignment_id}/reports")
def get_assignment_reports(assignment_id: str):
    assignment = quote(assignment_id, safe="")
    return request_json("Analyze", "GET", f"{ANALYZE_URL}/assignments/{assignment}/reports")

@app.put("/submissions/{submission_id}/report")
def retry_report(submission_id: UUID):
    return request_json("Analyze", "PUT", f"{ANALYZE_URL}/reports/{submission_id}")

@app.get("/", include_in_schema=False)
def dashboard():
    return FileResponse(Path(__file__).with_name("index.html"))
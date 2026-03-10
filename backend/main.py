from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse, JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from google.oauth2.credentials import Credentials
from dotenv import load_dotenv
from typing import Optional
from pathlib import Path
import json
import os

load_dotenv()

CREDENTIALS_FILE = Path(__file__).parent / "saved_credentials.json"

def save_credentials(creds: dict):
    with open(CREDENTIALS_FILE, "w") as f:
        json.dump(creds, f)

def load_saved_credentials() -> Optional[dict]:
    if CREDENTIALS_FILE.exists():
        with open(CREDENTIALS_FILE, "r") as f:
            return json.load(f)

app = FastAPI(title="Personal App - Google Tasks API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

APP_DIR = Path(__file__).parent.parent
app.mount("/static", StaticFiles(directory=str(APP_DIR)), name="static")

@app.get("/")
def serve_app():
    return FileResponse(str(APP_DIR / "index.html"))

SCOPES = ["https://www.googleapis.com/auth/tasks"]
CLIENT_CONFIG = {
    "web": {
        "client_id": os.getenv("GOOGLE_CLIENT_ID"),
        "client_secret": os.getenv("GOOGLE_CLIENT_SECRET"),
        "redirect_uris": [os.getenv("REDIRECT_URI", "http://localhost:3000/auth/callback")],
        "auth_uri": "https://accounts.google.com/o/oauth2/auth",
        "token_uri": "https://oauth2.googleapis.com/token",
    }
}

# Load saved credentials on startup
user_credentials: Optional[dict] = load_saved_credentials()


def get_flow(state: Optional[str] = None) -> Flow:
    flow = Flow.from_client_config(
        CLIENT_CONFIG,
        scopes=SCOPES,
        state=state,
    )
    flow.redirect_uri = CLIENT_CONFIG["web"]["redirect_uris"][0]
    return flow


def get_tasks_service():
    if not user_credentials:
        raise HTTPException(status_code=401, detail="Not authenticated. Visit /auth/login first.")
    creds = Credentials(**user_credentials)
    return build("tasks", "v1", credentials=creds)


# ── Auth ──────────────────────────────────────────────────────────────────────

@app.get("/auth/login")
def login():
    """Redirect the user to Google OAuth consent screen."""
    flow = get_flow()
    auth_url, state = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        prompt="consent",
    )
    return RedirectResponse(auth_url)


@app.get("/auth/callback")
def auth_callback(code: str, state: str):
    """Handle OAuth2 callback and store credentials."""
    global user_credentials
    flow = get_flow(state=state)
    flow.fetch_token(code=code)
    creds = flow.credentials
    user_credentials = {
        "token": creds.token,
        "refresh_token": creds.refresh_token,
        "token_uri": creds.token_uri,
        "client_id": creds.client_id,
        "client_secret": creds.client_secret,
        "scopes": list(creds.scopes),
    }
    save_credentials(user_credentials)
    return RedirectResponse("http://localhost:8000/")


@app.get("/auth/status")
def auth_status():
    """Check if the user is authenticated."""
    return {"authenticated": user_credentials is not None}


# ── Task Lists ─────────────────────────────────────────────────────────────────

@app.get("/tasklists")
def get_task_lists():
    """Get all task lists from Google Tasks."""
    service = get_tasks_service()
    result = service.tasklists().list().execute()
    return result.get("items", [])


# ── Tasks ─────────────────────────────────────────────────────────────────────

@app.get("/tasks")
def get_tasks(
    tasklist_id: str = "@default",
    page_token: Optional[str] = None,
    max_results: int = 20,
):
    """Get paginated tasks from a task list."""
    service = get_tasks_service()
    kwargs = dict(
        tasklist=tasklist_id,
        showCompleted=True,
        showHidden=True,
        maxResults=max_results,
    )
    if page_token:
        kwargs["pageToken"] = page_token
    result = service.tasks().list(**kwargs).execute()
    return {
        "items": result.get("items", []),
        "nextPageToken": result.get("nextPageToken"),
    }


@app.post("/tasks")
async def create_task(request: Request, tasklist_id: str = "@default"):
    """Create a new task."""
    service = get_tasks_service()
    body = await request.json()
    task = service.tasks().insert(tasklist=tasklist_id, body={
        "title": body.get("title", ""),
        "notes": body.get("notes", ""),
        "due": body.get("due"),  # RFC 3339 format, e.g. "2026-03-10T00:00:00.000Z"
    }).execute()
    return task


@app.patch("/tasks/{task_id}")
async def update_task(task_id: str, request: Request, tasklist_id: str = "@default"):
    """Update a task (title, notes, status)."""
    service = get_tasks_service()
    body = await request.json()
    task = service.tasks().patch(
        tasklist=tasklist_id,
        task=task_id,
        body=body,
    ).execute()
    return task


@app.post("/tasks/{task_id}/complete")
def complete_task(task_id: str, tasklist_id: str = "@default"):
    """Mark a task as completed."""
    service = get_tasks_service()
    task = service.tasks().patch(
        tasklist=tasklist_id,
        task=task_id,
        body={"status": "completed"},
    ).execute()
    return task


@app.delete("/tasks/{task_id}")
def delete_task(task_id: str, tasklist_id: str = "@default"):
    """Delete a task."""
    service = get_tasks_service()
    service.tasks().delete(tasklist=tasklist_id, task=task_id).execute()
    return {"message": "Tarea eliminada correctamente."}

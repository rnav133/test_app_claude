from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse, JSONResponse
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from google.oauth2.credentials import Credentials
from dotenv import load_dotenv
import os

load_dotenv()

app = FastAPI(title="Personal App - Google Tasks API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5500", "http://127.0.0.1:5500", "null"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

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

# In-memory token store (single user, dev only)
user_credentials: dict | None = None


def get_flow(state: str | None = None) -> Flow:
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
    return JSONResponse({"message": "Autenticación exitosa. Ya puedes usar la API."})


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
def get_tasks(tasklist_id: str = "@default"):
    """Get all tasks from a task list."""
    service = get_tasks_service()
    result = service.tasks().list(
        tasklist=tasklist_id,
        showCompleted=True,
        showHidden=True,
    ).execute()
    return result.get("items", [])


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

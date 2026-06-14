"""
PunjabiSTT - Speech-to-Text API for Punjabi language

This module implements a FastAPI web application that provides speech-to-text
functionality for the Punjabi language. It includes API endpoints, a web interface,
and background processing for audio transcription.

License: MIT
Copyright (c) 2023 Your Name or Organization
See LICENSE file for full license details.
"""
import os
import logging
import tempfile
import uuid
import time
import asyncio
import shutil
from typing import Dict, List, Optional, Union
from pathlib import Path
from datetime import datetime

from fastapi import FastAPI, File, UploadFile, Form, HTTPException, BackgroundTasks, Request, Depends, status
from fastapi.responses import JSONResponse, HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.security import HTTPBasic, HTTPBasicCredentials, APIKeyHeader, OAuth2PasswordRequestForm, OAuth2PasswordBearer
from starlette.middleware.sessions import SessionMiddleware
import uvicorn
import torch
from jinja2 import Environment, FileSystemLoader

# Import utility modules
from utils.transcribe import transcribe_audio, is_gpu_busy
from utils.audio import preprocess_audio
from utils.auth import (
    authenticate_user, validate_api_key, generate_api_key, create_user,
    create_access_token, load_users, get_current_user_from_session,
    get_user_api_keys, update_api_key_name, revoke_api_key, pwd_context,
    save_users, update_user_settings, get_user_settings, delete_user
)
from utils.file_utils import save_uploaded_file, delete_file
from utils.job_utils import create_job
from utils.job_storage import (
    save_job_to_disk, save_result_to_disk, load_jobs_from_disk,
    load_results_from_disk, delete_job_from_disk, clean_old_jobs
)
from utils.dependencies import get_current_user, get_current_api_user, admin_required

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("punjabistt_server.log")
    ]
)
logger = logging.getLogger("punjabistt")

# Debug the template loader
env = Environment(loader=FileSystemLoader("templates"))
logger.info(f"Available templates: {env.list_templates()}")

# Create necessary directories
os.makedirs("uploads", exist_ok=True)
os.makedirs("data/jobs", exist_ok=True)
os.makedirs("data/results", exist_ok=True)
os.makedirs("static", exist_ok=True)
os.makedirs("static/js", exist_ok=True)
os.makedirs("static/css", exist_ok=True)
os.makedirs("templates", exist_ok=True)

# Initialize the FastAPI app
app = FastAPI(
    title="PunjabiSTT API",
    description="Speech-to-Text API for Punjabi language",
    version="0.1.0",
    docs_url="/api/docs",
)

# Add session middleware for user sessions
app.add_middleware(SessionMiddleware, secret_key=os.environ.get("INDICSTT_SECRET_KEY", "your_secret_key"))

# Mount static files and templates
app.mount("/static", StaticFiles(directory="static"), name="static")

# Create a Jinja2 environment with template directory
templates_directory = "templates"
env = Environment(loader=FileSystemLoader(templates_directory))

# Register custom filters
def datetime_format(timestamp):
    """Format a timestamp as a human-readable date/time."""
    try:
        return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S")
    except (TypeError, ValueError):
        return "Unknown"

# Add filter to environment
env.filters["datetime_format"] = datetime_format

# Create templates with just the environment (not both directory and env)
templates = Jinja2Templates(env=env)

logger.info(f"Templates directory set to: {templates_directory}")

# In-memory job queue and results cache
job_queue = []
job_results = {}

# Available models and languages
SUPPORTED_MODELS = {
    "indicconformer_stt_pa_hybrid_rnnt_large": {
        "path": "./models/indicconformer_stt_pa_hybrid_rnnt_large.nemo",
        "languages": ["pa"],
        "decoders": ["rnnt", "ctc"]
    }
}

# Default model settings
DEFAULT_MODEL = "indicconformer_stt_pa_hybrid_rnnt_large"
DEFAULT_LANGUAGE = "pa"
DEFAULT_DECODER = "rnnt"

# Language display names
LANGUAGE_NAMES = {
    "pa": "Punjabi"
}

# Background task worker
async def process_queue():
    """Process jobs in the queue when resources are available"""
    while True:
        # Check if there are jobs in the queue
        if job_queue:
            # Sort the queue by priority (higher values first)
            job_queue.sort(key=lambda x: x.get("priority", 5), reverse=True)

            # Check if GPU is busy
            if not is_gpu_busy():
                job = job_queue.pop(0)
                logger.info(f"Processing job {job['job_id']} from queue")

                try:
                    # Delete the job from disk since we're processing it now
                    delete_job_from_disk(job["job_id"])

                    # Process the job
                    result = transcribe_audio(
                        audio_file=job["audio_file"],
                        model_path=job["model_path"],
                        language=job["language"],
                        decoder=job["decoder"],
                        batch_size=job.get("batch_size", 1),
                        use_chunking=job.get("use_chunking", True)
                    )

                    # Copy username from job to result
                    result["username"] = job.get("username")

                    # Store the result
                    job_results[job["job_id"]] = result

                    # Save result to disk
                    save_result_to_disk(job["job_id"], result)

                    # Clean up the audio file if requested
                    if job.get("cleanup", True) and os.path.exists(job["audio_file"]):
                        try:
                            os.remove(job["audio_file"])
                        except Exception as e:
                            logger.warning(f"Failed to remove temporary file: {e}")
                except Exception as e:
                    logger.error(f"Error processing job {job['job_id']}: {str(e)}")
                    error_result = {
                        "success": False,
                        "error": str(e),
                        "job_id": job["job_id"],
                        "username": job.get("username")
                    }
                    job_results[job["job_id"]] = error_result
                    save_result_to_disk(job["job_id"], error_result)
            else:
                logger.info("GPU is busy, waiting before processing queue")

        # Wait before checking again
        await asyncio.sleep(5)

# Start the background worker task
@app.on_event("startup")
async def startup_event():
    # Load saved jobs and results
    global job_queue, job_results

    # Load saved jobs into queue
    saved_jobs = load_jobs_from_disk()
    for job_id, job in saved_jobs.items():
        # Only add jobs that have valid audio files
        if os.path.exists(job.get("audio_file", "")):
            job_queue.append(job)
        else:
            # If audio file doesn't exist, delete the job
            delete_job_from_disk(job_id)

    # Load saved results
    job_results = load_results_from_disk()

    # Start the queue processing task
    asyncio.create_task(process_queue())

    # Clean old jobs (older than 30 days)
    clean_count = clean_old_jobs(30)
    logger.info(f"Cleaned {clean_count} old job results")

# Root endpoint - redirect to login if not authenticated
@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    # Check if user is logged in
    if "username" not in request.session:
        return RedirectResponse(url="/login", status_code=303)

    # Redirect to dashboard if logged in
    return RedirectResponse(url="/dashboard", status_code=303)

# API endpoint for file upload and transcription
@app.post("/transcribe")
async def transcribe(
    background_tasks: BackgroundTasks,
    audio_file: UploadFile = File(...),
    language: str = Form(DEFAULT_LANGUAGE),
    model: str = Form(DEFAULT_MODEL),
    async_mode: bool = Form(False),
    user: Dict = Depends(get_current_user)
):
    # Get user's preferred decoder from settings
    user_settings = get_user_settings(user["username"])
    decoder = user_settings.get("default_decoder", DEFAULT_DECODER)

    # Generate a job ID
    job_id = str(uuid.uuid4())
    temp_file_path = os.path.join("uploads", f"{job_id}{os.path.splitext(audio_file.filename)[1]}")

    # Save the uploaded file
    if not save_uploaded_file(audio_file, temp_file_path):
        raise HTTPException(status_code=500, detail="Failed to save uploaded file")

    # Validate model, language, and decoder
    if model not in SUPPORTED_MODELS:
        raise HTTPException(status_code=400, detail=f"Unsupported model: {model}")
    if language not in SUPPORTED_MODELS[model]["languages"]:
        raise HTTPException(status_code=400, detail=f"Unsupported language for this model")
    if decoder not in SUPPORTED_MODELS[model]["decoders"]:
        raise HTTPException(status_code=400, detail=f"Unsupported decoder for this model")

    # Create job
    job = create_job(job_id, temp_file_path, SUPPORTED_MODELS[model]["path"], language, decoder, async_mode)
    # Add username to job data
    job["username"] = user["username"]

    # Check GPU status - force async mode if GPU is busy
    gpu_busy = is_gpu_busy()
    if not async_mode and gpu_busy and torch.cuda.is_available():
        logger.info(f"GPU is busy, switching job {job_id} to async mode")
        async_mode = True
        job["async_mode"] = True

    if async_mode:
        # Add priority information (admin jobs get higher priority)
        job["priority"] = 10 if user.get("role") == "admin" else 5
        job_queue.append(job)
        # Save job to disk
        save_job_to_disk(job_id, job)
        return RedirectResponse(url=f"/results/{job_id}", status_code=303)
    else:
        try:
            result = transcribe_audio(
                audio_file=temp_file_path,
                model_path=job["model_path"],
                language=job["language"],
                decoder=job["decoder"]
            )
            # Add username to result
            result["username"] = user["username"]
            job_results[job_id] = result
            # Save result to disk
            save_result_to_disk(job_id, result)
            delete_file(temp_file_path)
            return RedirectResponse(url=f"/results/{job_id}", status_code=303)
        except Exception as e:
            logger.error(f"Transcription error: {str(e)}")
            raise HTTPException(status_code=500, detail=str(e))

# Results page
@app.get("/results/{job_id}", response_class=HTMLResponse)
async def view_results(request: Request, job_id: str):
    # Check if user is logged in
    user = get_current_user_from_session(request) if "username" in request.session else None

    # Check if the job is completed
    if job_id in job_results:
        result = job_results[job_id]
        return templates.TemplateResponse(
            "results.html",
            {
                "request": request,
                "result": result,
                "language_names": LANGUAGE_NAMES,
                "user": user,
                "navigation_items": get_navigation_items("results", user)
            }
        )

    # Check if the job is in the queue
    for job in job_queue:
        if job["job_id"] == job_id:
            # Check GPU status to give user more information
            gpu_available = torch.cuda.is_available()
            gpu_busy = is_gpu_busy() if gpu_available else False
            queue_position = [j["job_id"] for j in job_queue].index(job_id) + 1

            return templates.TemplateResponse(
                "pending.html",
                {
                    "request": request,
                    "job_id": job_id,
                    "language": job["language"],
                    "language_name": LANGUAGE_NAMES.get(job["language"], job["language"]),
                    "created_at": job.get("created_at", time.time()),
                    "decoder": job["decoder"],
                    "filename": job.get("original_filename", "Unknown file"),
                    "gpu_available": gpu_available,
                    "gpu_busy": gpu_busy,
                    "queue_position": queue_position,
                    "estimated_wait_time": queue_position * 5 if not gpu_busy else queue_position * 10,  # rough estimate
                    "user": user,
                    "navigation_items": get_navigation_items("results", user)
                }
            )

    # Job not found
    return templates.TemplateResponse(
        "error.html",
        {
            "request": request,
            "error": f"Job not found: {job_id}"
        },
        status_code=404
    )

# API endpoint to check job status
@app.get("/job/{job_id}")
async def get_job_status(job_id: str):
    # Check if the job is completed
    if job_id in job_results:
        return job_results[job_id]

    # Check if the job is in the queue
    for job in job_queue:
        if job["job_id"] == job_id:
            return {"job_id": job_id, "status": "pending"}

    # Job not found
    return JSONResponse(
        status_code=404,
        content={"error": f"Job not found: {job_id}"}
    )

# API endpoint to check server status
@app.get("/status")
async def get_status():
    return {
        "status": "running",
        "gpu_available": torch.cuda.is_available(),
        "gpu_busy": is_gpu_busy() if torch.cuda.is_available() else None,
        "queue_length": len(job_queue),
        "supported_models": list(SUPPORTED_MODELS.keys())
    }

security = HTTPBasic()
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login", auto_error=False)

@app.get("/register", response_class=HTMLResponse)
async def register_page(request: Request):
    """Display the registration page."""
    return templates.TemplateResponse(
        "register.html",
        {"request": request}
    )

@app.post("/auth/register")
async def register_user_form(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    confirm_password: str = Form(...)
):
    """Process registration form submission."""
    # Validate form data
    if password != confirm_password:
        return templates.TemplateResponse(
            "register.html",
            {
                "request": request,
                "error": "Passwords do not match",
                "username": username
            },
            status_code=400
        )

    # Create user
    success = create_user(username, password, role="user")
    if not success:
        return templates.TemplateResponse(
            "register.html",
            {
                "request": request,
                "error": "Username already exists",
                "username": username
            },
            status_code=400
        )

    # Registration successful
    return templates.TemplateResponse(
        "register.html",
        {
            "request": request,
            "success": "Registration successful. You can now log in.",
        }
    )

@app.post("/auth/api-key")
def create_api_key(user: Dict = Depends(get_current_user), name: str = Form(None)):
    """Generate an API key for the authenticated user."""
    key = generate_api_key(user["username"], name)
    return {"api_key": key}

@app.get("/auth/api-keys")
def list_api_keys(user: Dict = Depends(get_current_user)):
    """List all API keys for the current user."""
    keys = get_user_api_keys(user["username"])
    return {"api_keys": keys}

@app.put("/auth/api-key/{key_id}")
def rename_api_key(key_id: str, name: str = Form(...), user: Dict = Depends(get_current_user)):
    """Rename an API key."""
    # Check if this key belongs to the user
    user_keys = get_user_api_keys(user["username"])
    if key_id not in user_keys:
        raise HTTPException(status_code=404, detail="API key not found")

    if update_api_key_name(key_id, name):
        return {"success": True}
    else:
        raise HTTPException(status_code=500, detail="Failed to update API key name")

@app.delete("/auth/api-key/{key_id}")
def delete_api_key(key_id: str, user: Dict = Depends(get_current_user)):
    """Revoke an API key."""
    # Check if this key belongs to the user
    user_keys = get_user_api_keys(user["username"])
    if key_id not in user_keys:
        raise HTTPException(status_code=404, detail="API key not found")

    if revoke_api_key(key_id):
        return {"success": True}
    else:
        raise HTTPException(status_code=500, detail="Failed to revoke API key")

@app.post("/auth/change-password")
def change_password(
    current_password: str = Form(...),
    new_password: str = Form(...),
    user: Dict = Depends(get_current_user)
):
    """Change the user's password."""
    users = load_users()
    username = user["username"]

    # Verify current password
    if not pwd_context.verify(current_password, users[username]["password"]):
        raise HTTPException(status_code=400, detail="Current password is incorrect")

    # Update to new password
    users[username]["password"] = pwd_context.hash(new_password)
    save_users(users)
    return {"success": True}

@app.get("/auth/me")
def get_me(user: Dict = Depends(get_current_user)):
    """Get the current authenticated user."""
    return {"username": user["username"], "role": user["role"]}

@app.post("/auth/login")
async def login_user(
    request: Request,
    form_data: OAuth2PasswordRequestForm = Depends()
):
    """Process login form submission."""
    user = authenticate_user(form_data.username, form_data.password)
    if not user:
        return templates.TemplateResponse(
            "login.html",
            {
                "request": request,
                "error": "Invalid username or password",
                "username": form_data.username
            },
            status_code=401
        )

    access_token = create_access_token(data={"sub": user["username"]})
    # Set the token as a cookie
    response = RedirectResponse(url="/dashboard", status_code=303)
    response.set_cookie(
        key="access_token",
        value=f"Bearer {access_token}",
        httponly=True,
        max_age=1800  # 30 minutes
    )

    # Also store user info in the session
    request.session["username"] = user["username"]
    request.session["role"] = user["role"]
    return response

@app.get("/logout")
async def logout(request: Request):
    """Log out the user by clearing session and cookies."""
    response = RedirectResponse(url="/login", status_code=303)
    response.delete_cookie(key="access_token")
    request.session.clear()
    return response

@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard(request: Request, current_user: dict = Depends(get_current_user)):
    """User dashboard page."""
    model_info = {
        "model_name": DEFAULT_MODEL,
        "languages": SUPPORTED_MODELS[DEFAULT_MODEL]["languages"],
        "decoders": SUPPORTED_MODELS[DEFAULT_MODEL]["decoders"]
    }

    # Get user's jobs
    jobs = []
    for job_id, result in job_results.items():
        if "transcription" in result:
            jobs.append({
                "job_id": job_id,
                "status": "completed",
                "language": result.get("language", ""),
                "audio_file": result.get("audio_file", "Unknown"),
                "created_at": result.get("created_at", time.time()),
                "processing_time": result.get("processing_time", 0)
            })

    # Add pending jobs
    for job in job_queue:
        jobs.append({
            "job_id": job["job_id"],
            "status": "pending",
            "language": job["language"],
            "audio_file": os.path.basename(job["audio_file"]),
            "created_at": job.get("created_at", time.time())
        })

    # Sort jobs by creation time (newest first)
    jobs.sort(key=lambda x: x.get("created_at", 0), reverse=True)

    return templates.TemplateResponse(
        "dashboard.html",
        {
            "request": request,
            "user": current_user,
            "model_info": model_info,
            "language_names": LANGUAGE_NAMES,
            "jobs": jobs,
            "gpu_available": torch.cuda.is_available(),
            "gpu_busy": is_gpu_busy() if torch.cuda.is_available() else False,
            "navigation_items": get_navigation_items("dashboard", current_user)
        }
    )

@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    """Display the login page."""
    return templates.TemplateResponse(
        "login.html",
        {"request": request}
    )

@app.get("/transcribe-form", response_class=HTMLResponse)
async def transcribe_form(request: Request, current_user: dict = Depends(get_current_user)):
    """Display the transcription form page."""
    model_info = {
        "model_name": DEFAULT_MODEL,
        "languages": SUPPORTED_MODELS[DEFAULT_MODEL]["languages"],
        "decoders": SUPPORTED_MODELS[DEFAULT_MODEL]["decoders"]
    }

    # Get GPU status to inform the user
    gpu_available = torch.cuda.is_available()
    gpu_busy = is_gpu_busy() if gpu_available else False
    queue_length = len(job_queue)

    return templates.TemplateResponse(
        "transcribe_form.html",
        {
            "request": request,
            "user": current_user,
            "model_info": model_info,
            "language_names": LANGUAGE_NAMES,
            "gpu_available": gpu_available,
            "gpu_busy": gpu_busy,
            "queue_length": queue_length,
            "estimated_wait_time": queue_length * 5 if not gpu_busy else queue_length * 10,  # rough estimate
            "navigation_items": get_navigation_items("transcribe", current_user)
        }
    )

@app.get("/history", response_class=HTMLResponse)
async def history(request: Request, current_user: dict = Depends(get_current_user)):
    """Display the user's job history."""
    username = current_user["username"]

    # Get user's jobs from memory
    jobs = []

    # Add completed jobs from memory
    for job_id, result in job_results.items():
        if result.get("username") == username and "transcription" in result:
            jobs.append({
                "job_id": job_id,
                "status": "completed",
                "language": result.get("language", ""),
                "audio_file": result.get("audio_file", "Unknown"),
                "created_at": result.get("created_at", time.time()),
                "processing_time": result.get("processing_time", 0)
            })

    # Add pending jobs from memory
    for job in job_queue:
        if job.get("username") == username:
            jobs.append({
                "job_id": job["job_id"],
                "status": "pending",
                "language": job["language"],
                "audio_file": os.path.basename(job["audio_file"]),
                "created_at": job.get("created_at", time.time())
            })

    # Sort jobs by creation time (newest first)
    jobs.sort(key=lambda x: x.get("created_at", 0), reverse=True)

    return templates.TemplateResponse(
        "history.html",
        {
            "request": request,
            "user": current_user,
            "jobs": jobs,
            "language_names": LANGUAGE_NAMES,
            "navigation_items": get_navigation_items("history", current_user)
        }
    )

@app.get("/profile", response_class=HTMLResponse)
async def profile(request: Request, current_user: dict = Depends(get_current_user)):
    """Display the user's profile page."""
    # Get user settings
    user_settings = get_user_settings(current_user["username"])

    return templates.TemplateResponse(
        "profile.html",
        {
            "request": request,
            "user": current_user,
            "settings": user_settings,
            "decoders": [
                {"value": "rnnt", "label": "RNNT (Accurate)"},
                {"value": "ctc", "label": "CTC (Fast)"}
            ],
            "navigation_items": get_navigation_items("profile", current_user)
        }
    )

@app.post("/user/settings")
async def update_settings(
    request: Request,
    default_decoder: str = Form(...),
    user: Dict = Depends(get_current_user)
):
    """Update user settings."""
    # Validate the decoder
    if default_decoder not in ["rnnt", "ctc"]:
        raise HTTPException(status_code=400, detail="Invalid decoder option")

    # Update user settings
    success = update_user_settings(user["username"], {"default_decoder": default_decoder})
    if not success:
        raise HTTPException(status_code=500, detail="Failed to update settings")

    # Redirect back to profile page
    return RedirectResponse(url="/profile", status_code=303)

@app.get("/admin", response_class=HTMLResponse)
async def admin_panel(request: Request, current_user: dict = Depends(admin_required)):
    """Display the admin panel."""
    # Load all users
    users = load_users()
    # Add usernames to each user dictionary
    for username, user_data in users.items():
        user_data["username"] = username

    # Get system stats
    gpu_available = torch.cuda.is_available()
    gpu_busy = is_gpu_busy() if gpu_available else False
    stats = {
        "total_users": len(users),
        "total_jobs": len(job_results) + len(job_queue),
        "pending_jobs": len(job_queue),
        "completed_jobs": len(job_results),
        "gpu_available": gpu_available,
        "gpu_busy": gpu_busy,
        "gpu_threshold": 30  # Default threshold used in is_gpu_busy function
    }

    # Get queue statistics
    queued_jobs = sorted(job_queue, key=lambda x: x.get("priority", 5), reverse=True)

    return templates.TemplateResponse(
        "admin.html",
        {
            "request": request,
            "user": current_user,
            "users": list(users.values()),
            "stats": stats,
            "queued_jobs": queued_jobs,
            "navigation_items": get_navigation_items("admin", current_user)
        }
    )

@app.post("/admin/users")
async def create_admin_user(
    user_data: dict,
    current_user: dict = Depends(admin_required)
):
    """Create a new user (admin only)."""
    if not create_user(user_data["username"], user_data["password"], user_data["role"]):
        raise HTTPException(status_code=400, detail="Username already exists")
    return {"success": True}

@app.get("/admin/users/{username}")
async def get_user(
    username: str,
    current_user: dict = Depends(admin_required)
):
    """Get user details (admin only)."""
    users = load_users()
    if username not in users:
        raise HTTPException(status_code=404, detail="User not found")

    user_data = users[username].copy()
    user_data["username"] = username
    return user_data

@app.put("/admin/users/{username}")
async def update_user(
    username: str,
    user_data: dict,
    current_user: dict = Depends(admin_required)
):
    """Update a user (admin only)."""
    users = load_users()
    if username not in users:
        raise HTTPException(status_code=404, detail="User not found")

    if "password" in user_data and user_data["password"]:
        users[username]["password"] = pwd_context.hash(user_data["password"])
    if "role" in user_data:
        users[username]["role"] = user_data["role"]

    save_users(users)
    return {"success": True}

@app.delete("/admin/users/{username}")
async def delete_admin_user(
    username: str,
    current_user: dict = Depends(admin_required)
):
    """Delete a user (admin only)."""
    if username == current_user["username"]:
        raise HTTPException(status_code=400, detail="Cannot delete yourself")

    if not delete_user(username):
        raise HTTPException(status_code=404, detail="User not found")
    return {"success": True}

@app.post("/admin/queue/clear")
async def clear_queue(current_user: dict = Depends(admin_required)):
    """Clear the job queue (admin only)."""
    global job_queue
    job_queue.clear()
    return {"success": True}

@app.get("/admin/logs")
async def get_logs(current_user: dict = Depends(admin_required)):
    """Get the last 50 lines of the log file (admin only)."""
    try:
        with open("punjabistt_server.log", "r") as f:
            lines = f.readlines()
            return "".join(lines[-50:])  # Return last 50 lines
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error reading log file: {str(e)}")

@app.post("/admin/queue/prioritize/{job_id}")
async def prioritize_job(job_id: str, current_user: dict = Depends(admin_required)):
    """Prioritize a job in the queue (admin only)."""
    for job in job_queue:
        if job["job_id"] == job_id:
            # Increase priority to highest level
            job["priority"] = 100
            logger.info(f"Admin {current_user['username']} prioritized job {job_id}")
            return {"success": True}

    raise HTTPException(status_code=404, detail="Job not found in queue")

@app.get("/about", response_class=HTMLResponse)
async def about_page(request: Request):
    """Display the about page."""
    # Check if user is logged in to handle different navbar states
    user = get_current_user_from_session(request) if "username" in request.session else None

    return templates.TemplateResponse(
        "about.html",
        {
            "request": request,
            "user": user,
            "navigation_items": get_navigation_items("about", user)
        }
    )

@app.delete("/api/jobs/all")
async def delete_all_jobs(current_user: Dict = Depends(get_current_user)):
    """Delete all jobs for the current user."""
    username = current_user["username"]
    deleted_count = 0

    try:
        # Delete from job results
        jobs_to_delete = [
            job_id for job_id, job in job_results.items()
            if job.get("username") == username
        ]
        for job_id in jobs_to_delete:
            del job_results[job_id]
            deleted_count += 1
            delete_job_from_disk(job_id)

        # Delete from job queue
        job_queue[:] = [
            job for job in job_queue
            if job.get("username") != username
        ]
        deleted_count += len(jobs_to_delete)

        logger.info(f"User {username} deleted {deleted_count} jobs")
        return {"status": "success", "message": f"Deleted {deleted_count} jobs successfully"}
    except Exception as e:
        logger.error(f"Error deleting all jobs for user {username}: {str(e)}")
        return {"status": "error", "message": f"Failed to delete jobs: {str(e)}"}

@app.delete("/api/jobs/{job_id}")
async def delete_job(job_id: str, current_user: dict = Depends(get_current_user)):
    """Delete a specific job for the current user."""
    username = current_user["username"]

    # Check if job exists and belongs to user
    job_found = False

    # Check in completed jobs
    if job_id in job_results:
        job = job_results[job_id]
        if job.get("username") == username:
            # Delete from memory
            del job_results[job_id]
            job_found = True

            # Also delete from disk if file exists
            from utils.job_storage import delete_job_from_disk
            delete_job_from_disk(job_id)

    # Check in pending jobs
    for i, job in enumerate(job_queue):
        if job.get("job_id") == job_id and job.get("username") == username:
            # Remove from queue
            job_queue.pop(i)
            job_found = True

            # Also delete from disk if file exists
            from utils.job_storage import delete_job_from_disk
            delete_job_from_disk(job_id)
            break

    if not job_found:
        raise HTTPException(status_code=404, detail="Job not found or not owned by current user")

    return {"status": "success", "message": "Job deleted successfully"}

# Modify the get_navigation_items function to remove API Docs completely
def get_navigation_items(active_page: str, user: dict = None):
    """Generate navigation items based on user role."""
    # Check if user is admin - be defensive with the check
    is_admin = bool(user and user.get("role") == "admin")

    items = [
        {"name": "Dashboard", "url": "/dashboard", "icon": "fas fa-home", "active": active_page == "dashboard"},
        {"name": "Transcribe", "url": "/transcribe-form", "icon": "fas fa-microphone", "active": active_page == "transcribe"},
        {"name": "History", "url": "/history", "icon": "fas fa-history", "active": active_page == "history"},
    ]

    # No API Docs link for anyone - completely removed

    # Add Admin link for admin users
    if is_admin:
        items.append({"name": "Admin", "url": "/admin", "icon": "fas fa-cog", "active": active_page == "admin"})

    items.append({"name": "Profile", "url": "/profile", "icon": "fas fa-user", "active": active_page == "profile"})
    items.append({"name": "About", "url": "/about", "icon": "fas fa-info-circle", "active": active_page == "about"})
    items.append({"name": "Logout", "url": "/logout", "icon": "fas fa-sign-out-alt", "active": False})

    return items

if __name__ == "__main__":
    uvicorn.run("app:app", host="0.0.0.0", port=8010, reload=True)
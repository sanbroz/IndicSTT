"""
Job Storage Utilities for PunjabiSTT

This module handles persisting job data to disk and loading it back
on application startup.

License: MIT
Copyright (c) 2023 Your Name or Organization
See LICENSE file for full license details.
"""
import os
import json
import time
from typing import Dict, List, Any
from datetime import datetime

JOBS_DIR = "data/jobs"
RESULTS_DIR = "data/results"

# Ensure directories exist
os.makedirs(JOBS_DIR, exist_ok=True)
os.makedirs(RESULTS_DIR, exist_ok=True)

def save_job_to_disk(job_id: str, job_data: Dict[str, Any]) -> bool:
    """Save job data to disk."""
    try:
        # Create a copy to avoid modifying the original
        job_copy = job_data.copy()

        # Save the job data
        with open(os.path.join(JOBS_DIR, f"{job_id}.json"), "w") as f:
            json.dump(job_copy, f, indent=2)
        return True
    except Exception as e:
        print(f"Error saving job {job_id} to disk: {e}")
        return False

def save_result_to_disk(job_id: str, result_data: Dict[str, Any]) -> bool:
    """Save job result to disk."""
    try:
        # Create a copy to avoid modifying the original
        result_copy = result_data.copy()

        # Save the job data
        with open(os.path.join(RESULTS_DIR, f"{job_id}.json"), "w") as f:
            json.dump(result_copy, f, indent=2)
        return True
    except Exception as e:
        print(f"Error saving result {job_id} to disk: {e}")
        return False

def load_jobs_from_disk() -> Dict[str, Dict[str, Any]]:
    """Load all queued jobs from disk."""
    jobs = {}
    for filename in os.listdir(JOBS_DIR):
        if filename.endswith(".json"):
            job_id = filename[:-5]  # Remove .json extension
            try:
                with open(os.path.join(JOBS_DIR, filename), "r") as f:
                    job_data = json.load(f)
                    jobs[job_id] = job_data
            except Exception as e:
                print(f"Error loading job {job_id} from disk: {e}")
    return jobs

def load_results_from_disk() -> Dict[str, Dict[str, Any]]:
    """Load all job results from disk."""
    results = {}
    for filename in os.listdir(RESULTS_DIR):
        if filename.endswith(".json"):
            job_id = filename[:-5]  # Remove .json extension
            try:
                with open(os.path.join(RESULTS_DIR, filename), "r") as f:
                    result_data = json.load(f)
                    results[job_id] = result_data
            except Exception as e:
                print(f"Error loading result {job_id} from disk: {e}")
    return results

def delete_job_from_disk(job_id: str) -> bool:
    """Delete job data from disk."""
    try:
        # Delete job file if it exists
        job_path = os.path.join(JOBS_DIR, f"{job_id}.json")
        if os.path.exists(job_path):
            os.remove(job_path)

        # Delete result file if it exists
        result_path = os.path.join(RESULTS_DIR, f"{job_id}.json")
        if os.path.exists(result_path):
            os.remove(result_path)

        return True
    except Exception as e:
        print(f"Error deleting job {job_id} from disk: {e}")
        return False

def get_jobs_for_user(username: str) -> Dict[str, Dict[str, Any]]:
    """Get all jobs for a specific user."""
    all_jobs = load_jobs_from_disk()
    all_results = load_results_from_disk()

    user_jobs = {}

    # Add queued jobs
    for job_id, job_data in all_jobs.items():
        if job_data.get("username") == username:
            user_jobs[job_id] = job_data

    # Add completed jobs
    for job_id, result_data in all_results.items():
        if result_data.get("username") == username:
            user_jobs[job_id] = result_data

    return user_jobs

def clean_old_jobs(days: int = 30) -> int:
    """Clean job results older than the specified number of days."""
    cutoff_time = time.time() - (days * 24 * 60 * 60)
    removed_count = 0

    # Clean old results
    for filename in os.listdir(RESULTS_DIR):
        if filename.endswith(".json"):
            file_path = os.path.join(RESULTS_DIR, filename)
            try:
                with open(file_path, "r") as f:
                    result_data = json.load(f)

                # If created_at exists and is older than cutoff, delete
                created_at = result_data.get("created_at", 0)
                if created_at and created_at < cutoff_time:
                    os.remove(file_path)
                    removed_count += 1
            except Exception as e:
                print(f"Error cleaning old result {filename}: {e}")

    return removed_count

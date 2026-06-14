import time

# Dictionary to store job results
job_results = {}

def create_job(job_id, audio_file, model_path, language, decoder, async_mode):
    """Create a new job dictionary."""
    return {
        "job_id": job_id,
        "audio_file": audio_file,
        "model_path": model_path,
        "language": language,
        "decoder": decoder,
        "status": "pending",
        "created_at": time.time(),
        "async_mode": async_mode
    }

def update_job_status(job_id, status, result=None):
    """Update the status of a job."""
    job_results[job_id] = {"status": status, "result": result}

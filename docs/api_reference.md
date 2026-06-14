# API Reference

## Authentication

### `POST /auth/login`
Authenticate a user and retrieve a JWT token.

- **Request Body (Form Data):**
  - `username` (string): User's username.
  - `password` (string): User's password.

- **Response:**
  - `303 See Other`: Redirects with `access_token` in cookies.
  - `401 Unauthorized`: Invalid credentials.

---

## Transcription

### `POST /transcribe`
Submit an audio file for transcription.

- **Request Body (Multipart Form Data):**
  - `audio_file` (file): The audio file to transcribe.
  - `language` (string): Language code (e.g., `pa` for Punjabi).
  - `model` (string): Model name (e.g., `indicconformer_stt_pa_hybrid_rnnt_large`).
  - `async_mode` (string): Always set to `"true"`.
  - `decoder` (string): Decoder type (e.g., `"rnnt"`).

- **Response:**
  - `303 See Other`: Redirects to `/results/{job_id}`.
  - `200 OK`: Contains HTML with job ID.

---

### `GET /job/{job_id}`
Poll the status of a transcription job.

- **Path Parameter:**
  - `job_id` (string): The ID of the transcription job.

- **Response:**
  - `200 OK`: JSON with job status and transcription (if completed).
  - `404 Not Found`: Job ID does not exist.

---

## Admin Endpoints

### `GET /admin/system_status`
Retrieve system status, including GPU usage and queue metrics.

- **Response:**
  ```json
  {
    "gpu_usage": "50%",
    "queue_length": 5,
    "active_jobs": 2
  }
  ```

### `POST /admin/force_process`
Force process a specific job (admin only).

- **Request Body:**
  ```json
  {
    "job_id": "unique_job_id"
  }
  ```

- **Response:**
  ```json
  {
    "message": "Job processing started."
  }
  ```

---

## Example Workflow

1. Authenticate using `POST /auth/login` to get a session.
2. Submit an audio file using `POST /transcribe` and retrieve the `job_id`.
3. Poll the job status using `GET /job/{job_id}` until the transcription is complete.

---

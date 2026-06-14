#!/usr/bin/env python3
# filepath: /home/user/Projects/TTS/IndicSTT/scripts/app_api_client.py
import requests
import argparse
import json
import os
import time
import sys

def login(url, username, password):
    """Authenticate and get bearer token"""
    login_url = f"{url}/auth/login"
    data = {"username": username, "password": password}

    response = requests.post(login_url, data=data, allow_redirects=False)

    if response.status_code == 303:  # Successful login with redirect
        # Extract token from cookies
        cookies = response.cookies
        if 'access_token' in cookies:
            token = cookies['access_token']
            # Remove "Bearer " prefix if present
            if token.startswith("Bearer "):
                token = token[7:]
            return token

    print(f"Login failed: {response.status_code} - {response.text}")
    return None

def transcribe_audio(url, auth_type, auth_value, audio_file, language="pa",
                    model="indicconformer_stt_pa_hybrid_rnnt_large", async_mode=True):
    """Submit audio for transcription"""
    transcribe_url = f"{url}/transcribe"

    # Prepare headers based on auth type
    headers = {}
    if auth_type == "token":
        headers["Authorization"] = f"Bearer {auth_value}"
    elif auth_type == "api_key":
        headers["X-API-Key"] = auth_value

    # Prepare form data
    files = {"audio_file": open(audio_file, "rb")}
    data = {
        "language": language,
        "model": model,
        "async_mode": str(async_mode).lower()
    }

    response = requests.post(transcribe_url, headers=headers, files=files, data=data)

    if response.status_code == 200:
        return response.json()
    else:
        print(f"Transcription failed: {response.status_code} - {response.text}")
        return None

def transcribe_with_api_key(url, api_key, audio_file, language="pa",
                           model="indicconformer_stt_pa_hybrid_rnnt_large",
                           async_mode=True):
    """Transcribe audio using API key authentication"""
    transcribe_url = f"{url}/transcribe"

    # Ensure API key is formatted correctly
    if not api_key.strip():
        print("Error: API key cannot be empty")
        return None

    # Set up headers with API key
    headers = {"X-API-Key": api_key}

    # Ensure audio file exists
    if not os.path.exists(audio_file):
        print(f"Error: Audio file not found: {audio_file}")
        return None

    # Prepare multipart form data
    files = {"audio_file": open(audio_file, "rb")}
    data = {
        "language": language,
        "model": model,
        "async_mode": str(async_mode).lower()
    }

    # Make request with verbose output
    print(f"Sending request to {transcribe_url}")
    print(f"Headers: X-API-Key: [API KEY HIDDEN]")
    print(f"Data: {data}")
    print(f"File: {audio_file}")

    try:
        response = requests.post(transcribe_url, headers=headers, files=files, data=data)
        print(f"Response status code: {response.status_code}")

        # Print full response details if not successful
        if response.status_code != 200:
            print(f"Response content: {response.text}")
            print("\nDebugging tips:")
            print("1. Check that your API key is correct")
            print("2. Ensure you've generated the API key in the web interface")
            print("3. Try logging in to the web interface and regenerating the key")
            return None

        return response.json()
    except requests.exceptions.RequestException as e:
        print(f"Request error: {e}")
        return None

def check_job_status(url, auth_type, auth_value, job_id):
    """Check status of an async transcription job"""
    job_url = f"{url}/job/{job_id}"

    # Prepare headers based on auth type
    headers = {}
    if auth_type == "token":
        headers["Authorization"] = f"Bearer {auth_value}"
    elif auth_type == "api_key":
        headers["X-API-Key"] = auth_value

    response = requests.get(job_url, headers=headers)

    if response.status_code == 200:
        return response.json()
    else:
        print(f"Job status check failed: {response.status_code} - {response.text}")
        return None

def check_job_status_with_api_key(url, api_key, job_id):
    """Check status of an async job using API key"""
    job_url = f"{url}/job/{job_id}"
    headers = {"X-API-Key": api_key}

    try:
        response = requests.get(job_url, headers=headers)
        if response.status_code == 200:
            return response.json()
        else:
            print(f"Job status check failed: {response.status_code} - {response.text}")
            return None
    except requests.exceptions.RequestException as e:
        print(f"Request error: {e}")
        return None

def poll_job_until_complete(url, auth_type, auth_value, job_id, timeout=300, interval=5):
    """Poll job status until complete or timeout"""
    start_time = time.time()

    while time.time() - start_time < timeout:
        job_status = check_job_status(url, auth_type, auth_value, job_id)

        if not job_status:
            return None

        if job_status.get("status") == "completed":
            return job_status

        if job_status.get("status") == "failed":
            print(f"Job failed: {job_status.get('error', 'Unknown error')}")
            return job_status

        print(f"Job status: {job_status.get('status', 'unknown')} - Progress: {job_status.get('progress', 0)}%")
        time.sleep(interval)

    print(f"Timeout waiting for job completion after {timeout} seconds")
    return None

def main():
    parser = argparse.ArgumentParser(description="IndicSTT API Client")
    parser.add_argument("--url", default="http://localhost:8010", help="API server URL")
    parser.add_argument("--api-key", required=True, help="Your API key")
    parser.add_argument("--audio", required=True, help="Path to audio file")
    parser.add_argument("--language", default="pa", help="Language code (default: pa)")
    parser.add_argument("--model", default="indicconformer_stt_pa_hybrid_rnnt_large", help="Model name")
    parser.add_argument("--sync", action="store_true", help="Use synchronous mode")
    parser.add_argument("--wait", action="store_true", help="Wait for async job to complete")

    args = parser.parse_args()

    # Perform transcription
    result = transcribe_with_api_key(
        url=args.url,
        api_key=args.api_key,
        audio_file=args.audio,
        language=args.language,
        model=args.model,
        async_mode=not args.sync
    )

    if not result:
        sys.exit(1)

    print("\nTranscription result:")
    print(json.dumps(result, indent=2))

    # Wait for job if needed
    if not args.sync and args.wait and "job_id" in result:
        job_id = result["job_id"]
        print(f"\nWaiting for job {job_id} to complete...")

        max_retries = 30
        for i in range(max_retries):
            time.sleep(5)
            job_status = check_job_status_with_api_key(args.url, args.api_key, job_id)

            if not job_status:
                continue

            print(f"Status: {job_status.get('status', 'unknown')}")

            if job_status.get("status") == "completed":
                print("\nFinal result:")
                print(json.dumps(job_status, indent=2))
                break

            if job_status.get("status") == "failed":
                print(f"Job failed: {job_status.get('error', 'Unknown error')}")
                break

            if i == max_retries - 1:
                print("Timed out waiting for job to complete")

if __name__ == "__main__":
    main()
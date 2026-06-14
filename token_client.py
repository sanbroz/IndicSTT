#!/usr/bin/env python3

import requests
import argparse
import json
import os
import time
import sys
import re

def login(url, username, password):
    """Get JWT token from username/password via form-based authentication"""
    login_url = f"{url}/auth/login"

    # The server expects form data, not JSON
    form_data = {
        "username": username,
        "password": password,
    }

    # Use a session for proper cookie handling
    session = requests.Session()

    try:
        # Use form-encoded data
        response = session.post(login_url, data=form_data, allow_redirects=False)

        if response.status_code == 303:
            print(f"Login successful: {response.status_code}")
            print(f"Cookies: {dict(response.cookies)}")
            # Save these cookies for future requests
            return session, response.cookies.get('access_token')
        else:
            print(f"Login failed: {response.status_code}")
            print(f"Response: {response.text}")
            return None, None
    except requests.exceptions.ConnectionError:
        print(f"Connection error: Could not connect to {login_url}")
        return None, None
    except requests.exceptions.Timeout:
        print(f"Timeout error: The request to {login_url} timed out")
        return None, None
    except requests.exceptions.RequestException as e:
        print(f"Request error: {str(e)}")
        return None, None

def poll_job_until_complete(url, session, job_id, max_wait=300, poll_interval=5):
    """Poll a job until it completes or times out, then return the result using direct API endpoint"""
    if not session:
        print("Error: No valid session provided for polling")
        return None

    if not job_id:
        print("Error: No job ID provided for polling")
        return None

    start_time = time.time()
    print(f"Starting to poll job {job_id}")

    while (time.time() - start_time) < max_wait:
        try:
            # Use the direct API endpoint to check job status
            print(f"Polling {url}/job/{job_id}")
            response = session.get(f"{url}/job/{job_id}")

            # Check if the response is valid
            if response.status_code != 200:
                print(f"Error response: {response.status_code}, {response.text}")
                time.sleep(poll_interval)
                continue

            # Parse the JSON response
            print(f"Got response: {response.text}")
            data = response.json()

            # Check if transcription is completed and available
            if "transcription" in data:
                print(f"Found transcription in response")
                # Return the full JSON response instead of just the transcription text
                return data

            # Check for error
            if "error" in data:
                print(f"Error in job: {data['error']}")
                return None

            # Check status - if pending, wait and try again
            if data.get("status") == "pending":
                print(f"Job still pending, waiting {poll_interval}s")
                time.sleep(poll_interval)
                continue

            # Wait before trying again
            print(f"Unrecognized status: {data}, waiting {poll_interval}s")
            time.sleep(poll_interval)

        except Exception as e:
            print(f"Exception while polling: {str(e)}")
            time.sleep(poll_interval)

    print(f"Timed out after {max_wait} seconds")
    return None  # Timed out

def transcribe_audio(url, username, password, audio_file, language="pa", model="indicconformer_stt_pa_hybrid_rnnt_large"):
    """Transcribe audio using API calls"""
    # Validate inputs
    if not url or not url.startswith(("http://", "https://")):
        print(f"Error: Invalid URL: {url}")
        return None

    if not username or not password:
        print("Error: Username and password are required")
        return None

    if not audio_file:
        print("Error: Audio file path is required")
        return None

    # First authenticate
    session, token = login(url, username, password)
    if not session:
        print("Login failed")
        return None

    # Check if file exists
    if not os.path.exists(audio_file):
        print(f"File not found: {audio_file}")
        return None

    # Check file size
    try:
        file_size = os.path.getsize(audio_file)
        if file_size == 0:
            print(f"Error: File is empty: {audio_file}")
            return None
        print(f"File size: {file_size} bytes")
    except OSError as e:
        print(f"Error checking file size: {str(e)}")
        return None

    try:
        # Submit transcription request and get job ID
        job_id = None

        with open(audio_file, "rb") as file_obj:
            # Prepare multipart/form-data request
            files = {"audio_file": file_obj}
            data = {
                "language": language,
                "model": model,
                "async_mode": "true",  # Always use async mode
                "decoder": "rnnt"
            }

            print(f"Submitting transcription job to {url}/transcribe")
            print(f"Data: {data}")

            # Make the POST request
            response = session.post(f"{url}/transcribe", files=files, data=data)
            print(f"Response status: {response.status_code}")

            # Handle 303 redirect to get job ID
            if response.status_code == 303 and 'Location' in response.headers:
                redirect_url = response.headers['Location']
                if "/results/" in redirect_url:
                    job_id = redirect_url.split("/results/")[1]
                    print(f"Extracted job ID from redirect: {job_id}")
            elif response.status_code == 200:
                # Try to extract job ID from HTML response
                job_id_match = re.search(r'<strong>Job ID:</strong>\s*<span[^>]*>([^<]+)</span>', response.text)
                if job_id_match:
                    job_id = job_id_match.group(1).strip()
                    print(f"Extracted job ID from HTML: {job_id}")

        # If we have a job ID, poll for results
        if job_id:
            print(f"Polling for results of job {job_id}")
            data = poll_job_until_complete(url, session, job_id)
            # Return the full JSON response
            return data
        else:
            print("Failed to get job ID")
            return None

    except Exception as e:
        print(f"Error in transcription: {str(e)}")
        return None

def save_transcription_to_file(transcription, output_file):
    """Save the transcription text to a file"""
    # Validate inputs
    if not transcription:
        print("Error: No transcription text to save")
        return False

    if not output_file:
        print("Error: No output file specified")
        return False

    try:
        # Create directory if it doesn't exist
        output_dir = os.path.dirname(output_file)
        if output_dir and not os.path.exists(output_dir):
            try:
                os.makedirs(output_dir)
            except PermissionError:
                print(f"Error: Permission denied when creating directory: {output_dir}")
                return False
            except OSError as e:
                print(f"Error creating directory {output_dir}: {str(e)}")
                return False

        # Write the transcription text to the file
        with open(output_file, 'w', encoding='utf-8') as f:
            f.write(transcription)
        print(f"Transcription saved to {output_file}")
        return True
    except PermissionError:
        print(f"Error: Permission denied when writing to file: {output_file}")
        return False
    except OSError as e:
        print(f"Error saving transcription to file: {str(e)}")
        return False
    except Exception as e:
        print(f"Unexpected error saving transcription to file: {str(e)}")
        return False

def main():
    parser = argparse.ArgumentParser(description="IndicSTT Client - Speech-to-Text for Indic languages")
    parser.add_argument("--url", default="http://localhost:8010", help="API server URL")
    parser.add_argument("--username", help="Username for authentication")
    parser.add_argument("--password", help="Password for authentication")
    parser.add_argument("--audio", help="Path to audio file for transcription")
    parser.add_argument("--language", default="pa", help="Language code (default: pa)")
    parser.add_argument("--model", default="indicconformer_stt_pa_hybrid_rnnt_large", help="Model name")
    parser.add_argument("--poll-timeout", type=int, default=300, help="Maximum time (seconds) to poll for job results")
    parser.add_argument("--job-id", help="Job ID to poll instead of submitting a new job")
    parser.add_argument("--verbose", action="store_true", help="Show detailed progress and debugging information")
    parser.add_argument("--output", help="Save transcription to this file")
    parser.add_argument("--output-format", choices=["txt", "json"], default="txt",
                        help="Output file format (default: txt)")
    args = parser.parse_args()

    # If no arguments are provided, show help and exit
    if len(sys.argv) == 1:
        parser.print_help()
        sys.exit(0)

    # Set up output mode (verbose vs. quiet)
    if not args.verbose:
        # Suppress all print statements in quiet mode
        def noop(*args, **kwargs):
            pass
        # Use a global variable to avoid modifying builtin print
        global print
        _original_print = print
        print = noop

    # If job ID is provided, just poll that job
    if args.job_id:
        if not (args.username and args.password):
            if args.verbose:
                print = _original_print  # Restore print for error message
            parser.error("--username and --password are required when polling for a job")

        session, _ = login(args.url, args.username, args.password)
        if not session:
            if args.verbose:
                print = _original_print  # Restore print for error message
            sys.exit(1)

        try:
            result = poll_job_until_complete(
                url=args.url,
                session=session,
                job_id=args.job_id,
                max_wait=args.poll_timeout
            )
        except KeyboardInterrupt:
            if args.verbose:
                print = _original_print
            print("\nPolling interrupted by user")
            sys.exit(130)  # Standard exit code for SIGINT

        # Restore print for final output
        if not args.verbose:
            print = _original_print

        if result:
            # Save transcription to file if requested
            if args.output:
                if args.output_format == "json":
                    # Save the complete JSON result with job_id
                    with open(args.output, 'w', encoding='utf-8') as f:
                        json.dump(result, f, ensure_ascii=False, indent=2)
                    if args.verbose:
                        print(f"Result saved to {args.output} (JSON format)")
                else:
                    # For text format, extract just the transcription text
                    transcription = result.get("transcription", "")
                    save_transcription_to_file(transcription, args.output)
                    if args.verbose:
                        print(f"Transcription saved to {args.output}")
            else:
                # Print to console in specified format
                if args.output_format == "json":
                    # Print the full JSON result (already includes job_id)
                    print(json.dumps(result, ensure_ascii=False, indent=2))
                else:
                    # For text format, print just the transcription text
                    print(result.get("transcription", ""))
            return
        else:
            if args.verbose:
                print("Failed to get transcription within the timeout period")
            sys.exit(1)

    # Normal transcription mode - check for required arguments
    if not args.audio:
        if args.verbose:
            print = _original_print  # Restore print for error message
        parser.error("--audio is required for transcription")

    if not (args.username and args.password):
        if args.verbose:
            print = _original_print  # Restore print for error message
        parser.error("Both --username and --password are required")

    try:
        result = transcribe_audio(
            url=args.url,
            username=args.username,
            password=args.password,
            audio_file=args.audio,
            language=args.language,
            model=args.model
        )
    except KeyboardInterrupt:
        if args.verbose:
            print = _original_print
        print("\nTranscription interrupted by user")
        sys.exit(130)  # Standard exit code for SIGINT

    # Restore print for final output
    if not args.verbose:
        print = _original_print

    if result:
        # Save transcription to file if requested
        if args.output:
            if args.output_format == "json":
                # Save the complete JSON result
                # Just use the original complete result which includes job_id
                with open(args.output, 'w', encoding='utf-8') as f:
                    json.dump(result, f, ensure_ascii=False, indent=2)
                if args.verbose:
                    print(f"Result saved to {args.output} (JSON format)")
            else:
                # Save as plain text - just the transcription
                transcription = result.get("transcription", "")
                save_transcription_to_file(transcription, args.output)
                if args.verbose:
                    print(f"Transcription saved to {args.output}")
        else:
            # Print to console in specified format
            if args.output_format == "json":
                # Print the full JSON result
                # Just use the original complete result from the API
                print(json.dumps(result, ensure_ascii=False, indent=2))
            else:
                # Print plain text to console - just the transcription
                print(result.get("transcription", ""))
    else:
        if args.verbose:
            print("Failed to get transcription")
        sys.exit(1)

if __name__ == "__main__":
    main()
# IndicSTT Web Service PRD

## 1. Product Overview
A FastAPI-based service that enables users to transcribe audio files in Indic languages (including Punjabi) through both API and web interface, with queue management and GPU optimization built around the existing IndicSTT CLI capabilities.

For a detailed application overview, refer to the [Application Overview](docs/app_overview.md).

## 2. Core Features

### Audio Processing
- Upload support for common audio formats (MP3, WAV, FLAC, etc.)
- Live audio capture and real-time transcription
- Automatic format conversion using existing preprocessing functionality
- Language selection for transcription
- Decoder type selection (RNNT/CTC)
- Chunked processing for long audio files exceeding model limits:
  - Automatic detection of file length and segmentation into optimal chunks
  - Parallel or sequential processing of chunks based on resource availability
  - Smart result joining with appropriate punctuation and formatting

### Queue System
- Priority-based job processing (standard/priority)
- Simple file-based job queue using TOML files
- GPU usage monitoring leveraging existing `is_gpu_busy()` function
- Job status tracking (pending, processing, completed, failed)

### Authentication & Authorization
- Simple user account system using TOML files
- API key management stored in TOML files
- Basic role system (admin, regular user)
- Rate limiting based on user tier

## 3. File Structure

```
IndicSTT/
├── app.py               # FastAPI server entry point
├── app_cli.py           # Original CLI implementation
├── static/              # CSS, JS files (Bootstrap)
│   ├── js/
│   │   └── recorder.js  # Audio capture functionality
├── templates/           # HTML templates
├── data/
│   ├── config.toml      # Application configuration
│   ├── users.toml       # User accounts
│   ├── api_keys.toml    # API key storage
│   ├── jobs/            # Job files (one TOML per job)
│   └── results/         # Transcription results
├── uploads/             # Temporary audio file storage
├── models/              # STT models
└── utils/
    ├── auth.py          # Authentication helpers
    ├── queue.py         # Job queue management
    ├── transcribe.py    # Transcription wrapper
    ├── audio.py         # Audio processing utilities
    ├── realtime.py      # Real-time transcription handlers
    └── storage.py       # TOML file operations
```

## 4. API Endpoints

- **Authentication**: Login, token refresh, API key management
- **Transcription**: Submit jobs, check status, retrieve results
- **Live Audio**: WebSocket endpoint for real-time audio streaming
- **User Management**: Basic user operations
- **Admin**: System status, queue management

For detailed API documentation, refer to the [API Reference](docs/api_reference.md).

## 5. Web Interface Pages

### User Interface
- Login/register page
- Audio upload form with language/decoder options
- Live audio capture interface with real-time transcription display
- Job history and status view
- Result viewing with editable text box and download options
- Account settings

### Admin Interface
- User management (create, edit, delete)
- API key generation
- Queue monitoring dashboard
- System status overview

## 6. Data Storage

### TOML-Based Storage
- **users.toml**: User accounts with hashed passwords and roles
- **api_keys.toml**: API keys with associated user and permissions
- **jobs/**: One TOML file per job with status, parameters, and paths
- **config.toml**: System configuration including queue parameters

## 7. Additional Considerations (Detailed Implementation)

### Real-Time Audio Transcription
- Implement WebSocket connections for streaming audio from browser to server
- Create client-side audio capture using Web Audio API with chunking (5-10 second segments)
- Provide audio visualization during recording
- Implement low-latency processing pipeline for real-time results
- Display incremental results with word-by-word updates when possible
- Add controls for microphone selection, sensitivity adjustment
- Include pause/resume functionality for long recordings
- Implement automatic silence detection for session management

### File Locking and Concurrency
- Implement file locking using Python's `filelock` library when reading/writing TOML files
- Use atomic write patterns (write to temp file, then rename) to prevent data corruption
- Add simple retries with exponential backoff for file access conflicts

### Chunked Audio Processing
- Implement an audio chunking module using PyDub or FFmpeg
- Configure optimal chunk size based on model specifications (e.g., 30 seconds)
- Add smart overlap between chunks to prevent word splitting at boundaries
- Implement transcript joining with proper sentence formatting
- Display progress indicators for multi-chunk processing

### Result Presentation
- Interactive text editor for transcription results using a JavaScript library
- Word-level timestamps for long recordings (if supported by model)
- Simple text correction interface for users to fix transcription errors
- Export options: TXT, SRT, DOCX formats

### Periodic Cleanup
- Create a background task using Python's `threading.Timer` for regular cleanup
- Auto-delete temporary audio files after job completion (configurable retention period)
- Archive or purge old jobs and results based on user-defined retention policies
- Store cleanup configuration in the main config.toml file

### Logging System
- Use Python's built-in `logging` module with rotating file handlers
- Log all API requests, job status changes, and system events
- Implement different log levels (DEBUG, INFO, WARNING, ERROR)
- Create a simple log viewer in the admin interface

### Frontend Implementation
- Use Bootstrap 5 for responsive layouts and components
- Implement simple JavaScript (vanilla JS or minimal jQuery) for:
  - Form validation
  - Real-time job status updates using polling
  - Audio file preview before upload
  - Microphone access and audio visualization
  - Dynamic form elements for language selection
  - Editable text box with transcription results
  - Download buttons for results in various formats
- Create reusable templates with Jinja2 for consistent design

### GPU Management Integration
- Integrate the existing `is_gpu_busy()` function to check GPU availability
- Implement priority-based queue processing (admin/premium jobs get processed first)
- Reserve GPU resources for real-time transcription sessions
- Add configurable threshold settings in config.toml
- Provide manual override options for admins to force job processing

### Job Queue System
- Create a thread-safe job queue using the Python `queue` module plus TOML persistence
- Store job parameters, status, created/modified timestamps, and user info in TOML files
- Implement worker threads that pull from the queue when GPU resources are available
- Save queue state to TOML files to handle server restarts gracefully

### System Robustness
- Implement graceful shutdown that saves all state before exit
- Add simple health check endpoint for monitoring
- Include automated queue recovery on startup
- Limit concurrent API requests to prevent resource exhaustion
- Implement WebSocket connection health monitoring and automatic reconnection

### Security Measures
- Store passwords with bcrypt hashing
- Implement JWT-based authentication for API and sessions
- Rate limit API requests based on user tier
- Validate and sanitize all user input
- Secure WebSocket connections with proper authentication
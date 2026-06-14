# Application Overview

## Purpose
The IndicSTT Web Service is a FastAPI-based application designed to provide speech-to-text transcription for audio files in Indic languages, including Punjabi. It supports both API and web-based interfaces, leveraging GPU optimization and queue management for efficient processing.

## Architecture
- **Backend**: FastAPI framework for API and server-side logic.
- **Frontend**: HTML templates with Bootstrap for responsive design and JavaScript for interactivity.
- **Storage**: TOML files for configuration, user data, and job management.
- **Processing**: Integration with IndicSTT CLI for transcription tasks.
- **GPU Utilization**: Monitors and optimizes GPU usage for transcription jobs.

## Key Features
- Audio file upload and real-time transcription.
- Support for multiple audio formats (MP3, WAV, FLAC, etc.).
- Language and decoder selection for transcription.
- Priority-based job queue with GPU monitoring.
- WebSocket-based real-time transcription.
- Secure authentication and role-based access control.
- Interactive transcription result editor with export options.
- Admin dashboard for system monitoring and user management.

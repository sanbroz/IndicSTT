import os
import tempfile
import subprocess
from pydub import AudioSegment
import logging
import shutil
import wave
from typing import List  # Add this import

logger = logging.getLogger(__name__)

def preprocess_audio(audio_file, delete_original=False):
    """
    Convert audio to the required format: 16kHz, mono, 16-bit PCM
    Returns the path to the processed audio file
    """
    logger.info(f"Converting audio to 16kHz mono format: {audio_file}")

    # Create a temporary file with wav extension (for consistent processing)
    with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as tmp:
        tmp_file = tmp.name

    try:
        # First try using ffmpeg (more robust for various formats)
        ffmpeg_cmd = [
            'ffmpeg', '-y', '-i', audio_file,
            '-ar', '16000', '-ac', '1', '-acodec', 'pcm_s16le',
            '-hide_banner', '-loglevel', 'error', tmp_file
        ]

        logger.debug(f"Running FFmpeg command: {' '.join(ffmpeg_cmd)}")
        result = subprocess.run(ffmpeg_cmd, capture_output=True, text=True)

        if result.returncode != 0:
            logger.error(f"FFmpeg failed: {result.stderr}")
            raise Exception(f"FFmpeg conversion failed: {result.stderr}")

        # Verify the output file exists and is valid
        if not os.path.exists(tmp_file) or os.path.getsize(tmp_file) == 0:
            raise Exception("FFmpeg produced an empty or non-existent file")

        # Validate WAV file using wave module
        try:
            with wave.open(tmp_file, 'rb') as wave_file:
                frames = wave_file.getnframes()
                rate = wave_file.getframerate()
                channels = wave_file.getnchannels()
                logger.debug(f"WAV file validated: {frames} frames, {rate}Hz, {channels} channels")

                # Check if file is too short (less than 0.1 seconds)
                if frames / rate < 0.1:
                    logger.warning("Audio file is too short, may cause transcription issues")
        except Exception as wave_error:
            logger.error(f"Invalid WAV file: {str(wave_error)}")
            raise Exception(f"Invalid WAV file produced: {str(wave_error)}")

        if delete_original and os.path.exists(audio_file) and os.path.abspath(audio_file) != os.path.abspath(tmp_file):
            os.remove(audio_file)
            logger.debug(f"Deleted original file: {audio_file}")

        return tmp_file

    except Exception as e:
        logger.error(f"Error preprocessing audio: {str(e)}")
        # Clean up the temporary file
        if os.path.exists(tmp_file):
            try:
                os.remove(tmp_file)
            except:
                pass
        raise

def get_audio_duration(audio_file):
    """
    Get the duration of an audio file in seconds
    """
    try:
        # Try using wave module first (faster for WAV files)
        try:
            with wave.open(audio_file, 'rb') as wave_file:
                frames = wave_file.getnframes()
                rate = wave_file.getframerate()
                return frames / rate
        except:
            # Fall back to pydub for other formats
            audio = AudioSegment.from_file(audio_file)
            return len(audio) / 1000.0  # Convert from milliseconds to seconds
    except Exception as e:
        logger.error(f"Error getting audio duration: {str(e)}")
        return 0

def chunk_audio(file_path: str, chunk_size: int = 30, overlap: float = 2.0) -> List[str]:
    """
    Split a long audio file into chunks with overlap for better transcription.

    Args:
        file_path: Path to the audio file to chunk
        chunk_size: Size of each chunk in seconds
        overlap: Overlap between consecutive chunks in seconds

    Returns:
        List of paths to the created chunk files
    """
    import soundfile as sf
    import numpy as np

    try:
        # Read the audio file
        data, samplerate = sf.read(file_path)

        # Calculate chunk sizes in samples
        chunk_samples = int(chunk_size * samplerate)
        overlap_samples = int(overlap * samplerate)

        # Get total duration
        duration = len(data) / samplerate

        # If audio is shorter than chunk size, return the original
        if duration <= chunk_size:
            return [file_path]

        # Calculate number of chunks
        total_chunks = max(1, int(np.ceil((len(data) - overlap_samples) /
                                         (chunk_samples - overlap_samples))))

        chunk_files = []
        temp_dir = os.path.dirname(file_path)

        for i in range(total_chunks):
            start_sample = i * (chunk_samples - overlap_samples)
            end_sample = min(start_sample + chunk_samples, len(data))

            chunk_data = data[start_sample:end_sample]

            # Generate a unique name for the chunk
            chunk_path = os.path.join(
                temp_dir,
                f"{os.path.splitext(os.path.basename(file_path))[0]}_chunk{i}_{start_sample}_{end_sample}.wav"
            )

            # Write the chunk to a temporary file
            sf.write(chunk_path, chunk_data, samplerate)
            chunk_files.append(chunk_path)

            # If this is the last chunk and it's too short, don't include it
            if i == total_chunks - 1 and end_sample - start_sample < overlap_samples * 2:
                os.remove(chunk_path)
                chunk_files.pop()

        logger.info(f"Created {len(chunk_files)} chunks from audio file with {overlap}s overlap")
        return chunk_files

    except Exception as e:
        logger.error(f"Error chunking audio: {str(e)}")
        # If chunking fails, return the original file
        return [file_path]

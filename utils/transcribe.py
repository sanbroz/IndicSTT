import os
import time
import torch
import logging
import subprocess
import nemo.collections.asr as nemo_asr
from typing import List, Dict, Any, Optional, Union
import uuid
import tempfile
import traceback
import librosa  # For audio duration calculation

from .audio import preprocess_audio, chunk_audio
from utils.file_utils import validate_file
from .nemo_compat import normalize_transcription_text, restore_hybrid_rnnt_ctc_model, transcribe_with_optional_language
from .punctuation import PausePunctuator  # Import the new punctuation module

logger = logging.getLogger(__name__)

# Filter specific Megatron warnings about torch.cuda.amp deprecation
import warnings
# Update warning filters to use more specific patterns
warnings.filterwarnings("ignore", message=".*torch.cuda.amp.custom_fwd.*", category=FutureWarning)
warnings.filterwarnings("ignore", message=".*torch.cuda.amp.custom_bwd.*", category=FutureWarning)
warnings.filterwarnings("ignore", message=".*torch.cuda.amp.autocast.*", category=FutureWarning)

# Add patch to redirect torch.cuda.amp calls to torch.amp with cuda device type
# This monkey patch helps address the warnings in older libraries that haven't been updated yet
def _patch_torch_amp():
    if hasattr(torch.cuda, 'amp') and hasattr(torch, 'amp'):
        if not hasattr(torch.cuda.amp, '_patched_for_device_type'):
            # Save original functions
            orig_custom_fwd = torch.cuda.amp.custom_fwd
            orig_custom_bwd = torch.cuda.amp.custom_bwd

            # Create patched functions that add device_type='cuda'
            def patched_custom_fwd(*args, **kwargs):
                kwargs['device_type'] = 'cuda'
                return torch.amp.custom_fwd(*args, **kwargs)

            def patched_custom_bwd(*args, **kwargs):
                kwargs['device_type'] = 'cuda'
                return torch.amp.custom_bwd(*args, **kwargs)

            # Replace functions
            torch.cuda.amp.custom_fwd = patched_custom_fwd
            torch.cuda.amp.custom_bwd = patched_custom_bwd

            # Mark as patched
            torch.cuda.amp._patched_for_device_type = True
            logger.info("Patched torch.cuda.amp functions to use device_type='cuda'")

# Apply the patch
try:
    _patch_torch_amp()
except Exception as e:
    logger.warning(f"Failed to patch torch.cuda.amp: {e}")

_loaded_models = {}  # Cache for loaded models

def is_gpu_busy(threshold=30):
    """
    Check if GPU is already in use by checking utilization
    Returns True if GPU utilization is above threshold percentage

    Args:
        threshold (int): The utilization percentage threshold to consider GPU busy
                         Default is 30%

    Returns:
        bool: True if GPU utilization is above threshold, False otherwise
              Always returns False if CUDA is not available
    """
    if not torch.cuda.is_available():
        return False

    try:
        # Run nvidia-smi to get GPU utilization
        result = subprocess.run(
            ['nvidia-smi', '--query-gpu=utilization.gpu', '--format=csv,noheader,nounits'],
            capture_output=True,
            text=True,
            check=True
        )

        # Parse the output
        for line in result.stdout.strip().split('\n'):
            utilization = float(line.strip())
            if utilization > threshold:
                return True

        return False
    except (subprocess.SubprocessError, ValueError, FileNotFoundError):
        # If command fails or can't parse output, assume no issues
        return False

def load_model(model_path, device=None):
    """
    Load ASR model with caching
    """
    if model_path in _loaded_models:
        return _loaded_models[model_path]

    logger.info(f"Loading model from {model_path}...")

    # Determine device
    if device is None:
        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    # Load the model
    model, force_ctc_decoder = restore_hybrid_rnnt_ctc_model(model_path, map_location=device)
    if force_ctc_decoder:
        logger.warning("Installed NeMo cannot restore this model's multilingual RNNT head; using CTC decoder.")
    model.eval()
    model = model.to(device)

    # Cache the model
    _loaded_models[model_path] = model

    return model

def stitch_chunk_transcriptions(chunk_texts, language="pa", pause_durations=None, apply_punctuation=False):
    """
    Intelligently stitch together transcriptions from overlapping audio chunks

    Args:
        chunk_texts: List of transcription strings from each audio chunk
        language: Language ID for transcription-specific processing
        pause_durations: List of pause durations between chunks (optional)
        apply_punctuation: Whether to apply pause-based punctuation

    Returns:
        A single combined transcription with duplications removed
    """
    if not chunk_texts:
        return ""

    if len(chunk_texts) == 1:
        return chunk_texts[0]

    logger.info("Stitching together chunk transcriptions...")

    # Define the number of words to compare for overlap
    # This depends on the average words in the overlap time (e.g., 2 seconds)
    # Adjust based on language and average speaking rate
    compare_word_count = 5

    # TEMPORARILY DISABLED: Punctuation functionality
    # Initialize punctuator if needed
    punctuator = None
    if False:  # Disabled: apply_punctuation and pause_durations:
        try:
            punctuator = PausePunctuator(language)
            logger.info(f"Using pause-based punctuation for language: {language}")
            logger.info(f"Pause durations available: {len(pause_durations)}")
        except Exception as e:
            logger.error(f"Failed to initialize punctuator: {e}")

    # Function to tokenize text into words based on language
    def tokenize(text):
        # Simple whitespace tokenization works for most languages
        # For languages with different tokenization needs, add specific logic here
        return text.split()

    result_chunks = []
    result_chunks.append(chunk_texts[0])

    for i in range(1, len(chunk_texts)):
        current_text = chunk_texts[i]
        prev_text = chunk_texts[i-1]

        # Tokenize both texts
        current_tokens = tokenize(current_text)
        prev_tokens = tokenize(prev_text)

        # Not enough tokens to do matching
        if len(current_tokens) < 2 or len(prev_tokens) < 2:
            result_chunks.append(current_text)
            continue

        # Get the last N tokens from the previous chunk
        last_tokens = prev_tokens[-min(compare_word_count*2, len(prev_tokens)):]

        # Get the first N tokens from the current chunk
        first_tokens = current_tokens[:min(compare_word_count*2, len(current_tokens))]

        # Find the longest overlapping sequence
        overlap_end_idx = -1
        overlap_length = 0

        # Try different overlap sizes
        for check_size in range(min(len(last_tokens), len(first_tokens)), 0, -1):
            if last_tokens[-check_size:] == first_tokens[:check_size]:
                overlap_end_idx = check_size
                overlap_length = check_size
                break

        # TEMPORARILY DISABLED: Punctuation application
        punctuation = ""
        # Commented out to preserve for future improvement
        # if punctuator and pause_durations and i-1 < len(pause_durations):
        #     # Get text before and after potential punctuation point
        #     text_before = prev_text
        #     text_after = current_text
        #     pause_duration = pause_durations[i-1]
        #
        #     # Log the pause duration to help with debugging
        #     logger.info(f"Checking pause between chunks {i-1} and {i}: {pause_duration:.2f}s")
        #
        #     # Get appropriate punctuation
        #     try:
        #         punctuation = punctuator.determine_punctuation(
        #             pause_duration,
        #             text_before,
        #             text_after
        #         )
        #     except Exception as e:
        #         logger.error(f"Error determining punctuation: {e}")

        if overlap_end_idx > 0:
            # Overlap found, append the non-overlapping part
            logger.info(f"Found overlap of {overlap_length} tokens between chunks {i-1} and {i}")
            result_chunks.append(' '.join(current_tokens[overlap_end_idx:]))
        else:
            # No overlap found, append the current chunk
            result_chunks.append(current_text)

    # Join all processed chunks
    final_text = ' '.join(result_chunks)
    logger.info(f"Stitching complete. Character length: {len(final_text)}")
    return final_text

def transcribe_audio(
    audio_file: str,
    model_path: str = "./models/indicconformer_stt_pa_hybrid_rnnt_large.nemo",
    language: str = "pa",
    decoder: str = "rnnt",
    batch_size: int = 1,
    chunk_size: int = 30,
    use_chunking: bool = True,
    chunk_overlap: float = 2.0,  # Overlap parameter for better chunking
    apply_punctuation: bool = False  # DISABLED: New parameter for pause-based punctuation
) -> Dict[str, Any]:
    """
    Transcribe an audio file using the specified model and parameters

    Args:
        audio_file: Path to the audio file to transcribe
        model_path: Path to the .nemo model file
        language: Language ID for transcription
        decoder: Decoder type to use (rnnt or ctc)
        batch_size: Batch size for transcription
        chunk_size: Size of audio chunks in seconds (if chunking)
        use_chunking: Whether to chunk long audio files
        chunk_overlap: Overlap between consecutive chunks in seconds to avoid sentence breaks
        apply_punctuation: Whether to apply pause-based punctuation (TEMPORARILY DISABLED)

    Returns:
        Dictionary containing transcription results and metadata
    """
    # Override apply_punctuation to False temporarily
    apply_punctuation = False  # TEMPORARILY DISABLED

    start_time = time.time()
    job_id = str(uuid.uuid4())
    processed_audio = None

    try:
        validate_file(audio_file)

        logger.info(f"Processing audio file: {audio_file}")

        # Preprocess audio
        try:
            processed_audio = preprocess_audio(audio_file)
            logger.info(f"Audio preprocessing successful: {processed_audio}")
        except Exception as e:
            logger.error(f"Audio preprocessing failed: {str(e)}")
            return {
                "success": False,
                "error": f"Audio preprocessing failed: {str(e)}",
                "job_id": job_id
            }

        # Determine device - use CUDA if available and not too busy
        use_cuda = torch.cuda.is_available()
        if use_cuda and is_gpu_busy():
            logger.warning("GPU appears to be busy with other tasks")

        device = torch.device("cuda" if use_cuda else "cpu")
        logger.info(f"Using device: {device}")

        # Load model
        try:
            model = load_model(model_path, device)
            if decoder == "rnnt" and getattr(model, "_indicstt_force_ctc_decoder", False):
                logger.warning("RNNT decoder unavailable for this model/runtime combination; falling back to CTC.")
                decoder = "ctc"
            model.cur_decoder = decoder
        except Exception as e:
            logger.error(f"Failed to load model: {str(e)}")
            return {
                "success": False,
                "error": f"Failed to load model: {str(e)}",
                "job_id": job_id
            }

        # Handle chunking for long audio
        transcription = ""

        try:
            if use_chunking:
                chunk_files = chunk_audio(processed_audio, chunk_size=chunk_size, overlap=chunk_overlap)

                # If multiple chunks, process each one
                if len(chunk_files) > 1:
                    logger.info(f"Processing {len(chunk_files)} audio chunks with {chunk_overlap}s overlap")
                    all_chunk_texts = []

                    # TEMPORARILY DISABLED: Pause duration calculation
                    pause_durations = []
                    if False:  # Disabled: apply_punctuation:
                        logger.info("Calculating pause durations for punctuation (DISABLED)")
                        # Commented out to preserve for future improvement
                        # try:
                        #     # Compute original audio duration
                        #     orig_duration = librosa.get_duration(path=processed_audio)
                        #
                        #     # Compute chunk timestamps (start, end)
                        #     chunk_timestamps = []
                        #     for i, chunk_file in enumerate(chunk_files):
                        #         chunk_duration = librosa.get_duration(path=chunk_file)
                        #         # Calculate approximate start time based on chunk size and overlap
                        #         if i == 0:
                        #             start_time_chunk = 0
                        #         else:
                        #             start_time_chunk = (i * chunk_size) - chunk_overlap
                        #         end_time_chunk = min(start_time_chunk + chunk_duration, orig_duration)
                        #         chunk_timestamps.append((start_time_chunk, end_time_chunk))
                        #
                        #     # Calculate pause durations between chunks
                        #     for i in range(len(chunk_timestamps) - 1):
                        #         curr_end = chunk_timestamps[i][1]
                        #         next_start = chunk_timestamps[i + 1][0]
                        #         # Effective pause is the gap between chunks minus overlap
                        #         effective_pause = next_start - curr_end + chunk_overlap
                        #         pause_durations.append(max(0, effective_pause))
                        #         logger.info(f"Pause between chunks {i} and {i+1}: {effective_pause:.2f}s")
                        #
                        #     logger.info(f"Calculated {len(pause_durations)} pause durations")
                        # except Exception as e:
                        #     logger.error(f"Failed to calculate pause durations: {e}")
                            # Continue without punctuation if this fails

                    for i, chunk_file in enumerate(chunk_files):
                        logger.info(f"Transcribing chunk {i+1}/{len(chunk_files)}")
                        try:
                            chunk_results = transcribe_with_optional_language(model, [chunk_file], batch_size, language)

                            # Handle result format
                            chunk_text = normalize_transcription_text(chunk_results[0])
                            all_chunk_texts.append(chunk_text)
                        except Exception as chunk_error:
                            logger.error(f"Error processing chunk {i+1}: {str(chunk_error)}")
                            # Continue with other chunks even if one fails
                        finally:
                            # Clean up the chunk file
                            if chunk_file != processed_audio and os.path.exists(chunk_file):
                                try:
                                    os.remove(chunk_file)
                                except Exception as e:
                                    logger.warning(f"Could not remove chunk file {chunk_file}: {e}")

                    # Use post-processing to stitch the texts together without repetition
                    logger.info("Calling stitch_chunk_transcriptions (punctuation disabled)")

                    transcription = stitch_chunk_transcriptions(
                        all_chunk_texts,
                        language=language,
                        pause_durations=None,  # Disabled
                        apply_punctuation=False  # Disabled
                    )

                    # If no successful transcriptions, raise error
                    if not transcription.strip():
                        raise Exception("No text was transcribed from any audio chunk")
                else:
                    # Just one chunk (or no chunking needed)
                    logger.info("Processing audio as a single chunk")
                    transcription_results = transcribe_with_optional_language(model, [processed_audio], batch_size, language)
                    transcription = normalize_transcription_text(transcription_results[0])
            else:
                # Direct transcription without chunking
                logger.info("Processing audio without chunking")
                transcription_results = transcribe_with_optional_language(model, [processed_audio], batch_size, language)
                transcription = normalize_transcription_text(transcription_results[0])
        except Exception as e:
            logger.error(f"Transcription process failed: {str(e)}")
            return {
                "success": False,
                "error": f"Transcription failed: {str(e)}",
                "job_id": job_id,
                "debug_info": traceback.format_exc()
            }

        # Clean up
        if processed_audio != audio_file and os.path.exists(processed_audio):
            try:
                os.remove(processed_audio)
                logger.debug(f"Removed temporary processed audio file: {processed_audio}")
            except Exception as e:
                logger.warning(f"Could not remove temporary file {processed_audio}: {e}")

        end_time = time.time()
        processing_time = end_time - start_time

        transcription = normalize_transcription_text(transcription)

        # Check if transcription is empty
        if not transcription.strip():
            logger.warning("Transcription result is empty")
            return {
                "success": False,
                "error": "Transcription produced no text. The audio might be silent or in an unsupported language.",
                "job_id": job_id,
                "processing_time": processing_time
            }

        return {
            "success": True,
            "job_id": job_id,
            "transcription": transcription,
            "language": language,
            "decoder": decoder,
            "processing_time": processing_time,
            "model": os.path.basename(model_path),
            "audio_file": os.path.basename(audio_file)
        }

    except Exception as e:
        logger.error(f"Transcription error: {str(e)}", exc_info=True)
        return {
            "success": False,
            "error": str(e),
            "job_id": job_id,
            "traceback": traceback.format_exc()
        }
    finally:
        # Make sure we clean up resources even if an exception occurred
        if processed_audio and processed_audio != audio_file and os.path.exists(processed_audio):
            try:
                os.remove(processed_audio)
            except:
                pass
#!/usr/bin/env python3
import warnings
import argparse
import os
import torch
import subprocess
import tempfile
import time
from pydub import AudioSegment
import nemo.collections.asr as nemo_asr

from utils.nemo_compat import normalize_transcription_text, restore_hybrid_rnnt_ctc_model, transcribe_with_optional_language

# Filter specific Megatron warnings about torch.cuda.amp deprecation
warnings.filterwarnings("ignore", message=".*torch.cuda.amp.custom_fwd.*", category=FutureWarning)
warnings.filterwarnings("ignore", message=".*torch.cuda.amp.custom_bwd.*", category=FutureWarning)
warnings.filterwarnings("ignore", message=".*torch.cuda.amp.autocast.*", category=FutureWarning)


def get_args():
    parser = argparse.ArgumentParser(description="Speech-to-Text transcription using NeMo")
    parser.add_argument("audio_file", help="Path to the audio file to transcribe")
    parser.add_argument("--model", default="./models/indicconformer_stt_pa_hybrid_rnnt_large.nemo",
                        help="Path to the .nemo model file")
    parser.add_argument("--decoder", choices=["rnnt", "ctc"], default="rnnt",
                        help="Decoder type to use (default: rnnt)")
    parser.add_argument("--language", default="pa", help="Language ID for transcription (default: pa)")
    parser.add_argument("--output", help="Path to save the transcription text (optional)")
    parser.add_argument("--batch_size", type=int, default=1, help="Batch size for transcription")
    return parser.parse_args()


def preprocess_audio(audio_file):
    """
    Convert audio to the required format: 16kHz, mono, 16-bit PCM
    Returns the path to the processed audio file
    """
    print(f"Converting audio to 16kHz mono format...")

    # Create a temporary file with wav extension (for consistent processing)
    with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as tmp:
        tmp_file = tmp.name

    # Force overwrite using -y flag with ffmpeg
    subprocess.call(['ffmpeg', '-y', '-i', audio_file, '-ar', '16k', '-ac', '1',
                    '-acodec', 'pcm_s16le', '-hide_banner', '-loglevel', 'error', tmp_file])

    # No need for additional pydub processing - ffmpeg has already converted to the right format

    return tmp_file


def is_gpu_busy(threshold=30):
    """
    Check if GPU is already in use by checking utilization
    Returns True if GPU utilization is above threshold percentage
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


def main():
    args = get_args()
    processed_audio = None

    try:
        # Verify audio file exists
        if not os.path.isfile(args.audio_file):
            print(f"Error: Audio file '{args.audio_file}' not found.")
            return 1

        # Preprocess audio to ensure it's in the correct format
        processed_audio = preprocess_audio(args.audio_file)

        # Check if GPU is busy before loading model
        use_cuda = torch.cuda.is_available()
        if use_cuda and is_gpu_busy():
            print("\n⚠️  WARNING: GPU appears to be busy with other tasks.")
            print("This may significantly slow down transcription performance.")
            print("Options:")
            print("  1. Wait until GPU is free")
            print("  2. Continue anyway (may be slow)")
            print("  3. Use CPU instead")

            choice = input("\nEnter your choice (1/2/3) [default: 2]: ").strip() or "2"

            if choice == "1":
                print("Waiting for GPU to become available...")
                while is_gpu_busy():
                    time.sleep(5)
                print("GPU is now available.")
            elif choice == "3":
                use_cuda = False
                print("Using CPU for transcription.")

        # Load model
        print(f"Loading model from {args.model}...")
        device = torch.device("cuda" if use_cuda else "cpu")
        model, force_ctc_decoder = restore_hybrid_rnnt_ctc_model(args.model, map_location=device)

        # Configure device
        print(f"Using device: {device}")
        model.eval()
        model = model.to(device)

        # Set decoder type
        if args.decoder == "rnnt" and force_ctc_decoder:
            print("RNNT decoder is unavailable with the installed NeMo version; using CTC instead.")
            args.decoder = "ctc"
        model.cur_decoder = args.decoder
        print(f"Using {args.decoder.upper()} decoder with language ID: {args.language}")

        # Transcribe audio
        print(f"Transcribing audio...")
        transcription_results = transcribe_with_optional_language(model, [processed_audio], args.batch_size, args.language)

        # The transcribe method returns a list of transcriptions, one per audio file
        transcription = normalize_transcription_text(transcription_results[0])

        # Print result
        print(f"\n{args.decoder.upper()} result: {transcription}")

        # Save to file if requested
        if args.output:
            with open(args.output, 'w', encoding='utf-8') as f:
                f.write(transcription)
            print(f"Transcription saved to {args.output}")

        return 0

    finally:
        # Always clean up temporary file, even if an error occurred
        if processed_audio and os.path.exists(processed_audio) and processed_audio != args.audio_file:
            try:
                os.remove(processed_audio)
                print(f"Cleaned up temporary audio file")
            except Exception as e:
                print(f"Warning: Could not remove temporary file {processed_audio}: {e}")


if __name__ == "__main__":
    exit(main())

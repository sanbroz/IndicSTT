import os
import logging

logger = logging.getLogger(__name__)

def save_uploaded_file(upload_file, destination_path):
    """Save an uploaded file to the specified destination."""
    try:
        with open(destination_path, "wb") as dest_file:
            dest_file.write(upload_file.file.read())
        logger.info(f"File saved to {destination_path}")
        return True
    except Exception as e:
        logger.error(f"Failed to save file: {e}")
        return False

def delete_file(file_path):
    """Delete a file if it exists."""
    try:
        if os.path.exists(file_path):
            os.remove(file_path)
            logger.info(f"Deleted file: {file_path}")
    except Exception as e:
        logger.warning(f"Failed to delete file {file_path}: {e}")

def validate_file(file_path):
    """Validate if a file exists and is not empty."""
    if not os.path.exists(file_path) or os.path.getsize(file_path) == 0:
        raise Exception(f"Invalid file: {file_path}")

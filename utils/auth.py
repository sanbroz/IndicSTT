"""
Authentication and Authorization Utilities for PunjabiSTT

This module handles user authentication, API key generation, and role-based
access control for the PunjabiSTT web application.

License: MIT
Copyright (c) 2023 Your Name or Organization
See LICENSE file for full license details.
"""
import os
import toml
import secrets
from typing import Optional, Dict, Any
from passlib.context import CryptContext
from datetime import datetime, timedelta
from jose import JWTError, jwt
from fastapi import Depends, HTTPException, status, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

USERS_FILE = "data/users.toml"
API_KEYS_FILE = "data/api_keys.toml"

# Ensure data directory exists
os.makedirs("data", exist_ok=True)

# Use bcrypt consistently for password hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
SECRET_KEY = os.environ.get("INDICSTT_SECRET_KEY", "your_secret_key")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30

def hash_password(password: str) -> str:
    """Hash a password using bcrypt."""
    return pwd_context.hash(password)

def verify_password(plain_password, hashed_password):
    """Verify a password against a hash."""
    return pwd_context.verify(plain_password, hashed_password)

def load_users() -> Dict:
    """Load users from the TOML file."""
    if not os.path.exists(USERS_FILE):
        return {}
    return toml.load(USERS_FILE)

def save_users(users: Dict):
    """Save users to the TOML file."""
    with open(USERS_FILE, "w") as f:
        toml.dump(users, f)

def load_api_keys() -> Dict:
    """Load API keys from the TOML file."""
    if not os.path.exists(API_KEYS_FILE):
        return {}
    return toml.load(API_KEYS_FILE)

def save_api_keys(api_keys: Dict):
    """Save API keys to the TOML file."""
    with open(API_KEYS_FILE, "w") as f:
        toml.dump(api_keys, f)

def create_user(username: str, password: str, role: str = "user") -> bool:
    """Create a new user."""
    users = load_users()
    if username in users:
        return False  # User already exists
    users[username] = {
        "password": hash_password(password),
        "role": role,
        "settings": {
            "default_decoder": "rnnt",  # Default decoder setting
            "theme": "light"
        }
    }
    save_users(users)
    return True

def authenticate_user(username: str, password: str):
    """Authenticate a user by username and password."""
    users = load_users()
    user = users.get(username)
    if user and verify_password(password, user["password"]):
        return user
    return None

def create_access_token(data: dict):
    """Create a JWT access token."""
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

def generate_api_key(username: str, name: str = None) -> str:
    """Generate a new API key for a user."""
    api_keys = load_api_keys()
    key = secrets.token_hex(32)
    api_keys[key] = {
        "username": username,
        "created_at": datetime.now().timestamp(),
        "name": name or f"API Key ({datetime.now().strftime('%Y-%m-%d %H:%M')})"
    }
    save_api_keys(api_keys)
    return key

def get_user_api_keys(username: str) -> Dict:
    """Get all API keys for a user."""
    api_keys = load_api_keys()
    user_keys = {}
    for key, data in api_keys.items():
        if data.get("username") == username:
            user_keys[key] = data
    return user_keys

def update_api_key_name(key: str, name: str) -> bool:
    """Update the name of an API key."""
    api_keys = load_api_keys()
    if key not in api_keys:
        return False
    api_keys[key]["name"] = name
    save_api_keys(api_keys)
    return True

def revoke_api_key(key: str) -> bool:
    """Revoke (delete) an API key."""
    api_keys = load_api_keys()
    if key not in api_keys:
        return False
    del api_keys[key]
    save_api_keys(api_keys)
    return True

def validate_api_key(api_key: str) -> Optional[str]:
    """Validate an API key."""
    api_keys = load_api_keys()
    return api_keys.get(api_key, {}).get("username")

def delete_user(username: str) -> bool:
    """Delete a user from the system.

    Args:
        username: The username of the user to delete

    Returns:
        bool: True if user was deleted successfully, False otherwise
    """
    users = load_users()
    if username not in users:
        return False

    # Remove the user
    del users[username]

    # Save the updated users dictionary
    save_users(users)

    return True

def get_token_from_cookie(request: Request) -> Optional[str]:
    """Extract token from cookie."""
    cookie_authorization = request.cookies.get("access_token")
    if not cookie_authorization:
        return None

    scheme, token = cookie_authorization.split()
    if scheme.lower() != "bearer":
        return None

    return token

def get_current_user_from_token(token: str) -> Dict:
    """Get user information from a JWT token."""
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username = payload.get("sub")
        if username is None:
            return None

        users = load_users()
        user = users.get(username)
        if user:
            # Add username to the user dict
            user["username"] = username
            return user

    except JWTError:
        return None

    return None

def get_current_user_from_session(request: Request) -> Optional[Dict]:
    """Get user from session data."""
    username = request.session.get("username")
    if not username:
        return None

    users = load_users()
    user = users.get(username)
    if user:
        # Add username to the user dict
        user["username"] = username
        return user

    return None

def update_user_settings(username: str, settings: Dict[str, Any]) -> bool:
    """Update user settings."""
    users = load_users()
    if username not in users:
        return False

    # Create settings dict if it doesn't exist
    if "settings" not in users[username]:
        users[username]["settings"] = {}

    # Update only the provided settings
    for key, value in settings.items():
        users[username]["settings"][key] = value

    save_users(users)
    return True

def get_user_settings(username: str) -> Dict[str, Any]:
    """Get user settings."""
    users = load_users()
    if username not in users:
        return {}

    return users[username].get("settings", {})

"""
FastAPI Dependencies for PunjabiSTT

This module provides dependency functions for FastAPI endpoint protection,
including user authentication and role-based access control.

License: MIT
Copyright (c) 2023 Your Name or Organization
See LICENSE file for full license details.
"""
from typing import Dict, Optional
from fastapi import Depends, HTTPException, status, Request
from fastapi.security import OAuth2PasswordBearer
from utils.auth import get_token_from_cookie, get_current_user_from_token, get_current_user_from_session

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login", auto_error=False)

async def get_current_user(request: Request):
    """
    Get the current authenticated user from either token cookie or session.
    Raises an HTTPException if no valid authentication is found.
    """
    # First try to get user from session (faster)
    user = get_current_user_from_session(request)
    if user:
        return user

    # Then try to get from token
    token = get_token_from_cookie(request)
    if token:
        user = get_current_user_from_token(token)
        if user:
            return user

    # No valid authentication
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )

async def get_current_api_user(token: str = Depends(oauth2_scheme)):
    """Get the current authenticated API user."""
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = get_current_user_from_token(token)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return user

def admin_required(user: Dict = Depends(get_current_user)):
    """Check if the user is an admin."""
    if user.get("role") != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions",
        )
    return user

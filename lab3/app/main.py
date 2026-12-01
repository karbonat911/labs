import os
from datetime import timedelta

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordRequestForm

from app.auth import (
    ACCESS_TOKEN_EXPIRE_MINUTES,
    audit_logger,
    authenticate_user,
    create_access_token,
    create_refresh_token,
    create_user_with_hash,
    get_current_user,
    verify_refresh_token,
)
from app.database import (
    blacklist_refresh_token as add_to_blacklist,
    create_user,
    fake_users_db,
    get_user_by_username,
    revoke_all_user_tokens,
)
from app.models import RefreshToken, Token, User, UserCreate, UserLogin

app = FastAPI(title="JWT Protected Microservice", version="1.0.0")

allowed_origins = [
    origin.strip()
    for origin in os.getenv("ALLOWED_ORIGINS", "http://localhost:3000").split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "X-Requested-With"],
)


@app.get("/")
async def public_root():
    return {
        "message": "Welcome to JWT Protected Microservice!",
        "access_token_ttl_minutes": ACCESS_TOKEN_EXPIRE_MINUTES,
        "endpoints": {
            "public": ["/", "/public-info", "/docs", "/openapi.json"],
            "auth": ["/register", "/token", "/token/custom", "/refresh", "/logout", "/token/revoke-all"],
            "protected": ["/protected", "/protected/admin"],
        },
    }


@app.get("/public-info")
async def public_info():
    return {
        "public_data": {
            "app_name": "JWT Microservice",
            "version": "1.0.0",
            "status": "operational",
        },
        "note": "Full information available only with authentication",
    }


@app.post("/register", status_code=201)
async def register(user_data: UserCreate):
    if get_user_by_username(user_data.username):
        raise HTTPException(status_code=400, detail="Username already registered")
    user = create_user_with_hash(user_data)
    create_user(user)
    audit_logger.info("Registered user username=%s role=%s", user.username, user.role)
    return {
        "message": "User created successfully",
        "username": user.username,
        "email": user.email,
        "role": user.role,
    }


@app.post("/token", response_model=Token)
async def login(form_data: OAuth2PasswordRequestForm = Depends()):
    user = authenticate_user(form_data.username, form_data.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    claims = {"sub": user.username, "role": user.role}
    access_token = create_access_token(
        data=claims,
        expires_delta=timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),
    )
    refresh_token = create_refresh_token(data=claims)
    return {"access_token": access_token, "refresh_token": refresh_token, "token_type": "bearer"}


@app.post("/token/custom", response_model=Token)
async def login_custom(login_data: UserLogin):
    user = authenticate_user(login_data.username, login_data.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
        )
    claims = {"sub": user.username, "role": user.role}
    access_token = create_access_token(data=claims)
    refresh_token = create_refresh_token(data=claims)
    return {"access_token": access_token, "refresh_token": refresh_token, "token_type": "bearer"}


@app.post("/refresh", response_model=Token)
async def refresh_token(refresh_data: RefreshToken):
    user = verify_refresh_token(refresh_data.refresh_token)
    add_to_blacklist(refresh_data.refresh_token)
    claims = {"sub": user.username, "role": user.role}
    new_access_token = create_access_token(data=claims)
    new_refresh_token = create_refresh_token(data=claims)
    audit_logger.info("Rotated refresh token for username=%s", user.username)
    return {
        "access_token": new_access_token,
        "refresh_token": new_refresh_token,
        "token_type": "bearer",
    }


@app.post("/logout")
async def logout(refresh_data: RefreshToken):
    user = verify_refresh_token(refresh_data.refresh_token)
    add_to_blacklist(refresh_data.refresh_token)
    audit_logger.info("Logged out username=%s", user.username)
    return {"message": "Successfully logged out"}


@app.post("/token/revoke-all")
async def revoke_all_tokens(current_user: User = Depends(get_current_user)):
    ts = revoke_all_user_tokens(current_user.username)
    audit_logger.info("Revoked all refresh tokens for username=%s", current_user.username)
    return {
        "message": f"All refresh tokens for {current_user.username} revoked",
        "revoked_before": ts,
    }


@app.get("/protected")
async def protected_endpoint(current_user: User = Depends(get_current_user)):
    return {
        "message": f"Hello, {current_user.username}! This is protected information",
        "user_data": {
            "username": current_user.username,
            "email": current_user.email,
            "role": current_user.role,
            "created_at": current_user.created_at.isoformat(),
        },
    }


@app.get("/protected/admin")
async def admin_endpoint(current_user: User = Depends(get_current_user)):
    if current_user.role != "admin":
        audit_logger.warning("Access denied to /protected/admin for username=%s", current_user.username)
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    return {
        "message": "Admin panel",
        "users": [
            {"username": u.username, "role": u.role, "email": u.email}
            for u in fake_users_db.values()
        ],
    }

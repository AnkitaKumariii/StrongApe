from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.core.config import settings
from app.controllers.user import UserController
from app.core.rate_limit import limit_by_ip, hit
from app.schemas.user import UserCreate, UserLogin, UserOut, Token, GoogleAuthInput

router = APIRouter()

@router.get("/config")
async def get_config():
    return {"google_client_id": settings.GOOGLE_CLIENT_ID}

@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED,
             dependencies=[limit_by_ip("register", 10, 3600)])
async def register(user_in: UserCreate, db: AsyncSession = Depends(get_db)):
    return await UserController.register(db=db, user_in=user_in)

@router.post("/login", response_model=Token, dependencies=[limit_by_ip("login", 30, 300)])
async def login(credentials: UserLogin, db: AsyncSession = Depends(get_db)):
    # Also limit attempts per account, so one account can't be brute-forced from many IPs.
    await hit(f"login:account:{credentials.username_or_email.strip().lower()}", 10, 900)
    return await UserController.login(db=db, credentials=credentials)

@router.post("/google", response_model=Token, dependencies=[limit_by_ip("google", 30, 300)])
async def google_login(payload: GoogleAuthInput, db: AsyncSession = Depends(get_db)):
    return await UserController.google_auth(db=db, credential=payload.credential)

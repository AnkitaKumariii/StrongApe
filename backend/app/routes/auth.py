from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.core.config import settings
from app.controllers.user import UserController
from app.core import rate_limit
from app.core.errors import UnauthorizedException
from app.core.rate_limit import TooManyRequestsException, client_ip, limit_by_ip
from app.schemas.user import UserCreate, UserLogin, UserOut, Token, GoogleAuthInput

router = APIRouter()

@router.get("/config")
async def get_config():
    return {"google_client_id": settings.GOOGLE_CLIENT_ID}

@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED,
             dependencies=[limit_by_ip("register", 10, 3600)])
async def register(user_in: UserCreate, db: AsyncSession = Depends(get_db)):
    return await UserController.register(db=db, user_in=user_in)

# Failed logins are counted per account *and* address, so someone guessing at an
# account from elsewhere can't lock its owner out. A much higher per-account cap
# still stops guessing spread over many addresses.
LOGIN_FAILS_PER_ADDRESS = 10
LOGIN_FAILS_PER_ACCOUNT = 100
LOGIN_FAIL_WINDOW = 900


@router.post("/login", response_model=Token, dependencies=[limit_by_ip("login", 30, 300)])
async def login(credentials: UserLogin, request: Request, db: AsyncSession = Depends(get_db)):
    account = credentials.username_or_email.strip().lower()
    per_address = f"login_fail:{account}:ip:{client_ip(request)}"
    per_account = f"login_fail:{account}"
    if settings.RATE_LIMIT_ENABLED and (
        await rate_limit.current(per_address, LOGIN_FAIL_WINDOW) >= LOGIN_FAILS_PER_ADDRESS
        or await rate_limit.current(per_account, LOGIN_FAIL_WINDOW) >= LOGIN_FAILS_PER_ACCOUNT
    ):
        raise TooManyRequestsException(LOGIN_FAIL_WINDOW)
    try:
        token = await UserController.login(db=db, credentials=credentials)
    except UnauthorizedException:
        if settings.RATE_LIMIT_ENABLED:
            await rate_limit.increment(per_address, LOGIN_FAIL_WINDOW)
            await rate_limit.increment(per_account, LOGIN_FAIL_WINDOW)
        raise
    await rate_limit.clear(per_address)
    return token

@router.post("/google", response_model=Token, dependencies=[limit_by_ip("google", 30, 300)])
async def google_login(payload: GoogleAuthInput, db: AsyncSession = Depends(get_db)):
    return await UserController.google_auth(db=db, credential=payload.credential)

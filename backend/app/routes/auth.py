from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.core.config import settings
from app.controllers.user import UserController
from app.core import rate_limit
from app.core.errors import UnauthorizedException
from app.core.rate_limit import TooManyRequestsException, client_ip, limit_by_ip
from app.services.user import UserService
from app.schemas.user import UserCreate, UserLogin, UserOut, Token, GoogleAuthInput

router = APIRouter()

@router.get("/config")
async def get_config():
    return {"google_client_id": settings.GOOGLE_CLIENT_ID}

@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED,
             dependencies=[limit_by_ip("register", 10, 3600)])
async def register(user_in: UserCreate, db: AsyncSession = Depends(get_db)):
    return await UserController.register(db=db, user_in=user_in)

# Failed logins are counted per account *and* address. The per-address cap stops one
# caller guessing. The much higher per-account cap stops guessing spread over many
# addresses; it does not apply from an address that has signed in to the account
# before, so a stranger sending wrong passwords can't lock the owner out.
LOGIN_FAILS_PER_ADDRESS = 10
LOGIN_FAILS_PER_ACCOUNT = 100
LOGIN_FAIL_WINDOW = 900
KNOWN_ADDRESS_WINDOW = 30 * 24 * 3600


@router.post("/login", response_model=Token, dependencies=[limit_by_ip("login", 30, 300)])
async def login(credentials: UserLogin, request: Request, db: AsyncSession = Depends(get_db)):
    identifier = credentials.username_or_email.strip().lower()
    # Count a username and an email of the same user as one account.
    user = await UserService.get_by_email_or_username(db=db, identifier=credentials.username_or_email)
    account = f"user:{user.id}" if user else f"name:{identifier}"
    ip = client_ip(request)
    per_address = f"login_fail:{account}:ip:{ip}"
    per_account = f"login_fail:{account}"
    known_address = f"login_ok:{account}:ip:{ip}"
    if settings.RATE_LIMIT_ENABLED:
        if await rate_limit.current(per_address, LOGIN_FAIL_WINDOW) >= LOGIN_FAILS_PER_ADDRESS:
            raise TooManyRequestsException(LOGIN_FAIL_WINDOW)
        if (
            await rate_limit.current(per_account, LOGIN_FAIL_WINDOW) >= LOGIN_FAILS_PER_ACCOUNT
            and await rate_limit.current(known_address, KNOWN_ADDRESS_WINDOW) == 0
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
    if settings.RATE_LIMIT_ENABLED:
        await rate_limit.increment(known_address, KNOWN_ADDRESS_WINDOW)
    return token

@router.post("/google", response_model=Token, dependencies=[limit_by_ip("google", 30, 300)])
async def google_login(payload: GoogleAuthInput, db: AsyncSession = Depends(get_db)):
    return await UserController.google_auth(db=db, credential=payload.credential)

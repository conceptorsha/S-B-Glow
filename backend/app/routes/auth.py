from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.dependencies import get_db
from app.schemas.auth import RegisterIn, UserOut
from app.services.auth import register_customer
from fastapi.security import OAuth2PasswordRequestForm
from app.schemas.auth import TokenOut
from app.security import create_access_token
from app.services.auth import authenticate

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(data: RegisterIn, db: Session = Depends(get_db)):
    """Create a new customer account."""
    user = register_customer(db, data)
    return user
@router.post("/login", response_model=TokenOut)

def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    """Log in with email (in the username field) and password. Returns an access token."""
    user = authenticate(db, form.username, form.password)
    issued = create_access_token(user.id)
    return TokenOut(access_token=issued.token, expires_at=issued.expires_at)


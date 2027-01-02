import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator

from ..security import guard
from ..services import services

router = APIRouter(prefix="/api/auth", tags=["accounts"])


class Login(BaseModel):
    username: str = Field(pattern=r"^[A-Za-z0-9_]{3,24}$")
    password: str = Field(min_length=1, max_length=128)

    @field_validator("username")
    @classmethod
    def lower(cls, name):
        return name.lower()  # "Priya" and "priya" are the same account


class Register(Login):
    password: str = Field(min_length=10, max_length=128)


def _sign_in(request, response, name, role):
    services.accounts.end(
        request.cookies.get(guard.COOKIE)
    )  # never reuse an old session
    token, csrf = services.accounts.start(name, role)
    response.set_cookie(
        guard.COOKIE,
        token,
        max_age=8 * 3600,
        httponly=True,
        samesite="strict",
        secure=guard.is_https(request),
        path="/",
    )
    return {"name": name, "role": role, "csrf": csrf}


@router.get("/me")
def me(request: Request):
    return services.accounts.session(request.cookies.get(guard.COOKIE)) or {
        "name": None
    }


@router.post("/guest")
def guest(request: Request, response: Response):
    return _sign_in(request, response, f"guest-{secrets.token_hex(4)}", "analyst")


@router.post("/register")
def register(body: Register, request: Request, response: Response):
    if body.username == "admin" or not services.accounts.create(
        body.username, body.password
    ):
        raise HTTPException(409, "That username is not available")
    return _sign_in(request, response, body.username, "analyst")


@router.post("/login")
def login(body: Login, request: Request, response: Response):
    key = (guard.visitor(request), body.username)
    if services.accounts.locked(key):
        raise HTTPException(429, "Too many wrong passwords. Try again in 15 minutes.")
    role = services.accounts.check(body.username, body.password, key)
    if not role:
        raise HTTPException(401, "Wrong username or password")
    return _sign_in(request, response, body.username, role)


@router.post("/logout")
def logout(request: Request, response: Response, _=Depends(guard.user)):
    services.accounts.end(request.cookies.get(guard.COOKIE))
    response.delete_cookie(guard.COOKIE, path="/")
    return {"ok": True}

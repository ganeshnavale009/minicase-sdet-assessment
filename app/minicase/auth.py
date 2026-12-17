"""Bearer-token login with two roles."""

from fastapi import Header

from .errors import ApiError

TOKENS = {
    "reviewer-token-7f3a": "reviewer",
    "reader-token-2c9d": "reader",
}


def current_role(authorization: str | None = Header(default=None)) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise ApiError(401, "Missing or invalid token")
    role = TOKENS.get(authorization.removeprefix("Bearer ").strip())
    if role is None:
        raise ApiError(401, "Missing or invalid token")
    return role


def require_reviewer(authorization: str | None = Header(default=None)) -> str:
    role = current_role(authorization)
    if role != "reviewer":
        raise ApiError(403, "This action needs the reviewer role")
    return role

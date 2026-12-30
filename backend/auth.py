from dataclasses import dataclass
from secrets import compare_digest
from uuid import UUID

import jwt
from fastapi import HTTPException, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .config import Settings


@dataclass(frozen=True)
class Principal:
    id: str
    role: str


class Auth:
    def __init__(self, settings: Settings):
        self.settings = settings
        if settings.auth_mode == "supabase":
            self.issuer = f"{settings.supabase_url}auth/v1"
            self.keys = jwt.PyJWKClient(
                self.issuer + "/.well-known/jwks.json", timeout=4
            )

    def __call__(
        self,
        auth: HTTPAuthorizationCredentials | None = Security(
            HTTPBearer(auto_error=False)
        ),
    ) -> Principal:
        denied = HTTPException(
            401, "Invalid access token", headers={"WWW-Authenticate": "Bearer"}
        )
        if not auth or len(auth.credentials) > 8192:
            raise denied
        token = auth.credentials
        if self.settings.auth_mode == "demo":
            if compare_digest(
                token.encode(), self.settings.demo_token.get_secret_value().encode()
            ):
                return Principal("demo", "admin")
            raise denied
        try:
            key = self.keys.get_signing_key_from_jwt(token)
            claims = jwt.decode(
                token,
                key,
                algorithms=["ES256", "RS256"],
                issuer=self.issuer,
                audience="authenticated",
                options={"require": ["sub", "exp", "iat"]},
            )
            if claims.get("role") != "authenticated":
                raise denied
            uid = str(UUID(claims["sub"]))
        except jwt.PyJWKClientConnectionError:
            raise HTTPException(503, "Authentication unavailable") from None
        except (jwt.PyJWTError, ValueError, TypeError, AttributeError, OverflowError):
            raise denied from None
        metadata = claims.get("app_metadata")
        role = metadata.get("app_role") if isinstance(metadata, dict) else None
        if role not in ("support", "finance", "admin"):
            raise HTTPException(403, "Role required")
        return Principal(uid, role)

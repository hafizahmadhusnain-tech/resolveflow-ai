from dataclasses import dataclass
from secrets import compare_digest
from uuid import UUID

import jwt
from fastapi import HTTPException, Request, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .boundary import Window
from .config import Settings


@dataclass(frozen=True)
class Principal:
    id: str
    role: str


class Auth:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.limits = Window()
        if settings.auth_mode == "supabase":
            self.issuer = f"{settings.supabase_url}auth/v1"
            self.keys = jwt.PyJWKClient(
                self.issuer + "/.well-known/jwks.json", timeout=4
            )

    def viewer(self, request: Request) -> Principal:
        if self.settings.auth_mode == "showcase":
            # Only these read projections can use the synthetic cross-domain identity.
            if (request.method, request.scope["route"].path) in {
                ("GET", "/dashboard/overview"),
                ("GET", "/dashboard/policies"),
                ("POST", "/dashboard/records/{kind}"),
                ("GET", "/support/drafts/{ticket_id}"),
                ("GET", "/invoices/{invoice_id}/reports"),
                ("GET", "/dashboard/history/{key}"),
            }:
                return self._principal("showcase", "viewer")
            raise HTTPException(403, "Read-only demo")
        raise HTTPException(403, "Public demo disabled")

    def __call__(
        self,
        auth: HTTPAuthorizationCredentials | None = Security(
            HTTPBearer(auto_error=False)
        ),
    ) -> Principal:
        denied = HTTPException(
            401, "Invalid access token", headers={"WWW-Authenticate": "Bearer"}
        )
        if (
            self.settings.auth_mode == "showcase"
            or not auth
            or len(auth.credentials) > 8192
        ):
            raise denied
        token = auth.credentials
        if self.settings.auth_mode == "demo":
            if compare_digest(
                token.encode(), self.settings.demo_token.get_secret_value().encode()
            ):
                return self._principal("demo", "admin")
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
        if (
            not isinstance(metadata, dict)
            or metadata.get("tenant_id") != self.settings.workspace
        ):
            raise HTTPException(403, "Workspace access denied")
        role = metadata.get("app_role")
        if role not in ("support", "finance", "admin"):
            raise HTTPException(403, "Role required")
        return self._principal(uid, role)

    def _principal(self, uid: str, role: str) -> Principal:
        wait = self.limits.check("principal", uid, self.settings.requests_per_minute)
        if wait:
            raise HTTPException(
                429, "Rate limit exceeded", headers={"Retry-After": str(wait)}
            )
        return Principal(uid, role)

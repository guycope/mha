"""MHA RP Chatbot - CSRF Protection Middleware"""
from fastapi import Request, HTTPException
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response
from typing import List
import re


class CSRFProtectionMiddleware(BaseHTTPMiddleware):
    """
    CSRF Protection Middleware for state-changing requests.
    
    Since this API uses JWT tokens (not cookies), CSRF risk is lower.
    However, we still validate Origin/Referer headers for additional security.
    """
    
    def __init__(self, app, allowed_origins: List[str] = None):
        super().__init__(app)
        self.allowed_origins = allowed_origins or []
        # HTTP methods that don't need CSRF protection (safe methods)
        self.safe_methods = {"GET", "HEAD", "OPTIONS", "TRACE"}
    
    async def dispatch(self, request: Request, call_next):
        # Skip CSRF check for safe methods
        if request.method in self.safe_methods:
            return await call_next(request)
        
        # Skip CSRF check for API endpoints that use JWT authentication
        # (JWT in Authorization header is not vulnerable to CSRF)
        if request.url.path.startswith("/api/"):
            # Still validate Origin header if present
            origin = request.headers.get("origin")
            if origin and self.allowed_origins:
                # Check if origin is in allowed list
                if not self._is_origin_allowed(origin):
                    raise HTTPException(
                        status_code=403,
                        detail="Origin not allowed"
                    )
            return await call_next(request)
        
        # For non-API endpoints (like form submissions), require CSRF token
        # This is a placeholder for future form-based endpoints
        return await call_next(request)
    
    def _is_origin_allowed(self, origin: str) -> bool:
        """Check if the origin is in the allowed list."""
        for allowed in self.allowed_origins:
            if allowed == "*":
                return True
            if allowed == origin:
                return True
            # Support wildcard subdomains (e.g., *.example.com)
            if "*" in allowed:
                pattern = re.escape(allowed).replace(r"\*", r"[^.]+")
                if re.match(f"^{pattern}$", origin):
                    return True
        return False


def get_csrf_middleware(allowed_origins: List[str] = None):
    """
    Factory function to create CSRF middleware with allowed origins.
    
    Usage in main.py:
        from app.csrf_protection import get_csrf_middleware
        
        app.add_middleware(
            get_csrf_middleware(allowed_origins=["http://localhost:3000", "https://yourdomain.com"])
        )
    """
    def middleware_factory(app):
        return CSRFProtectionMiddleware(app, allowed_origins=allowed_origins)
    return middleware_factory

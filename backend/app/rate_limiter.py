"""MHA RP Chatbot - Rate Limiting"""
from slowapi import Limiter
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from fastapi import Request
from fastapi.responses import JSONResponse

# Create rate limiter instance
limiter = Limiter(key_func=get_remote_address)

# Rate limit configurations
AUTH_RATE_LIMIT = "5/minute"  # 5 requests per minute for auth endpoints
API_RATE_LIMIT = "100/minute"  # 100 requests per minute for general API endpoints
CHAT_RATE_LIMIT = "30/minute"  # 30 messages per minute for chat endpoints


@limiter.request_filter
def ip_whitelist(request: Request) -> bool:
    """Skip rate limiting for localhost (development)."""
    return request.client.host in ["127.0.0.1", "localhost", "::1"]


async def rate_limit_exceeded_handler(request: Request, exc: RateLimitExceeded) -> JSONResponse:
    """Handle rate limit exceeded exceptions."""
    return JSONResponse(
        status_code=429,
        content={
            "detail": "Rate limit exceeded. Please try again later.",
            "retry_after": str(exc.detail),
        },
    )

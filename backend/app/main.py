"""MHA RP Chatbot - Main Application"""
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from app.database import init_db
from app.routers import chat, players, characters, models, prompts, scenarios, wiki, chatbots, settings, auth, users, usage
from app.services.seed_data import seed_initial_data
from app.rate_limiter import limiter, rate_limit_exceeded_handler
from app.csrf_protection import CSRFProtectionMiddleware
import os


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize database and seed data on startup."""
    await init_db()
    await seed_initial_data()
    yield


app = FastAPI(
    title="My Hero Academia RP Chatbot",
    description="An AI-powered roleplaying chatbot set in the My Hero Academia universe",
    version="0.1.0",
    lifespan=lifespan,
)

# Add CORS middleware for cross-origin requests
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:8000", "http://127.0.0.1:8000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Add CSRF protection middleware
app.add_middleware(
    CSRFProtectionMiddleware,
    allowed_origins=["http://localhost:3000", "http://localhost:8000", "http://127.0.0.1:8000"]
)

# Add rate limiter
app.state.limiter = limiter
app.add_exception_handler(429, rate_limit_exceeded_handler)

# Include routers
app.include_router(chat.router)
app.include_router(players.router)
app.include_router(characters.router)
app.include_router(models.router)
app.include_router(prompts.router)
app.include_router(chatbots.router)
app.include_router(settings.router)
app.include_router(auth.router)
app.include_router(users.router)
app.include_router(scenarios.router)
app.include_router(wiki.router)
app.include_router(usage.router)


# Serve frontend
frontend_path = "/app/frontend"


@app.get("/")
async def serve_frontend():
    """Serve the frontend HTML."""
    frontend_file = os.path.join(frontend_path, "index.html")
    if os.path.exists(frontend_file):
        return FileResponse(frontend_file)
    return {"message": "MHA RP Chatbot API is running. Frontend not found.", "path": frontend_path, "exists": os.path.exists(frontend_path)}

@app.get("/login")
async def serve_login_page():
    """Serve the login page."""
    login_file = os.path.join(frontend_path, "login.html")
    if os.path.exists(login_file):
        return FileResponse(login_file)
    return {"message": "Login page not found."}


@app.get("/profile")
async def serve_profile_page():
    """Serve the user profile page."""
    profile_file = os.path.join(frontend_path, "profile.html")
    if os.path.exists(profile_file):
        return FileResponse(profile_file)
    return {"message": "Profile page not found."}


@app.get("/admin")
async def serve_admin_page():
    """Serve the admin panel page."""
    admin_file = os.path.join(frontend_path, "admin.html")
    if os.path.exists(admin_file):
        return FileResponse(admin_file)
    return {"message": "Admin page not found."}


@app.get("/models")
async def serve_models_page():
    """Serve the model management page."""
    models_file = os.path.join(frontend_path, "models.html")
    if os.path.exists(models_file):
        return FileResponse(models_file)
    return {"message": "Models page not found."}


@app.get("/mha/characters")
async def serve_characters_page():
    """Serve the characters management page."""
    characters_file = os.path.join(frontend_path, "characters.html")
    if os.path.exists(characters_file):
        return FileResponse(characters_file)
    return {"message": "Characters page not found."}


@app.get("/chat/{chatbot_id}")
async def serve_chat_page(chatbot_id: int):
    """Serve the chat page for a specific chatbot."""
    chat_file = os.path.join(frontend_path, "chat.html")
    if os.path.exists(chat_file):
        return FileResponse(chat_file)
    return {"message": "Chat page not found."}


@app.get("/mha/wiki")
async def serve_wiki_page():
    """Serve the wiki integration page."""
    wiki_file = os.path.join(frontend_path, "wiki.html")
    if os.path.exists(wiki_file):
        return FileResponse(wiki_file)
    return {"message": "Wiki integration page not found."}

# Mount static files
if os.path.exists(frontend_path):
    app.mount("/static", StaticFiles(directory=frontend_path), name="static")


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy", "service": "mha-rp-chatbot"}

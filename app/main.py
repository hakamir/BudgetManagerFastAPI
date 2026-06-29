from fastapi import FastAPI
from app.config import settings
from app.routers import auth

app = FastAPI(debug=settings.debug)

app.include_router(auth.router)
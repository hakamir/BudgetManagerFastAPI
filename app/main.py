from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api.errors import register_exception_handlers
from app.config import settings
from app.routers import accounts
from app.routers import auth
from app.routers import categories
from app.routers import transactions
from app.routers import users
from app.routers import analytics
from app.routers import recurring
from app.routers import sharing

app = FastAPI(debug=settings.debug)
register_exception_handlers(app)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)

app.include_router(accounts.router)
app.include_router(auth.router)
app.include_router(categories.router)
app.include_router(transactions.router)
app.include_router(users.router)
app.include_router(analytics.router)
app.include_router(recurring.router)
app.include_router(sharing.router)
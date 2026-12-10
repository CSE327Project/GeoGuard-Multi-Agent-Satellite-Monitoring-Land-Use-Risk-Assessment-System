from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware

from app.config import CORS_ORIGINS
from app.errors import (
    ApiError,
    api_error_handler,
    validation_error_handler,
)
from app.routes import change_detection, health, imagery, reports, search

app = FastAPI(title="GeoGuard API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_exception_handler(ApiError, api_error_handler)
app.add_exception_handler(RequestValidationError, validation_error_handler)

app.include_router(health.router)
app.include_router(search.router)
app.include_router(imagery.router)
app.include_router(change_detection.router)
app.include_router(reports.router)

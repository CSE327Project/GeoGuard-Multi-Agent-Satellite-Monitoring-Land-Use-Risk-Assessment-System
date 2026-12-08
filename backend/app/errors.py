from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class ApiError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        self.message = message
        self.status_code = status_code


async def api_error_handler(request: Request, exc: ApiError):
    return JSONResponse(status_code=exc.status_code, content={"error": exc.message})


async def validation_error_handler(request: Request, exc: RequestValidationError):
    """Return bad input in the same {"error": "..."} shape as every other error,
    so the frontend only has to handle one format."""
    errors = exc.errors()
    if errors:
        first = errors[0]
        field = str(first["loc"][-1]) if first.get("loc") else "request"
        message = f"Invalid '{field}': {first.get('msg', 'invalid value')}"
    else:
        message = "Invalid request."
    return JSONResponse(status_code=422, content={"error": message})

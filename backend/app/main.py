from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api.v1.accounts import router as accounts
from app.api.v1.check_ins import router as check_ins
from app.api.v1.health import router
from app.api.v1.inventory import router as inventory
from app.api.v1.onboarding import router as onboarding
from app.core.errors import ApiError

app = FastAPI(title="GreenTrack API", version="1.0.0")
app.include_router(router, prefix="/api/v1")
app.include_router(accounts, prefix="/api/v1")
app.include_router(check_ins, prefix="/api/v1")
app.include_router(inventory, prefix="/api/v1")
app.include_router(onboarding, prefix="/api/v1")


@app.middleware("http")
async def protect_api(request: Request, call_next):
    if (request.method not in {"GET", "HEAD", "OPTIONS"}
            and request.headers.get("sec-fetch-site") in {"cross-site", "same-site"}):
        response = JSONResponse({"code": "FORBIDDEN", "message": "Open GreenTrack directly."}, 403)
    else:
        response = await call_next(request)
    if request.url.path.startswith("/api/v1/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(ApiError)
async def api_error(_request: Request, error: ApiError):
    return JSONResponse(error.detail, status_code=error.status_code)


@app.exception_handler(RequestValidationError)
async def validation_error(_request: Request, error: RequestValidationError):
    first = error.errors()[0]
    field = first["loc"][-1]
    message = first["msg"].removeprefix("Value error, ")
    return JSONResponse({"code": "VALIDATION_ERROR", "message": f"{field}: {message}"}, 422)

from fastapi import FastAPI
from app.routes import auth
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.errors import AppError
app = FastAPI()
@app.exception_handler(AppError)
async def app_error_handler(request: Request, exc: AppError):
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
app.include_router(auth.router)

@app.get("/health")
def health():
    return {"status": "ok"}
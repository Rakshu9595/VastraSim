
"""
FitMirror AI - FastAPI Application

Main entry point for the virtual try-on AI service.

Responsibilities:
1. Initialize FastAPI.
2. Register API routes.
3. Configure CORS.
4. Initialize the AI model.
5. Provide health and readiness endpoints.
6. Handle application startup and shutdown.
"""

import asyncio
import logging
import os
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from api.routes import router, health_router
from model.loader import (
    load_pipeline,
    unload_pipeline,
    is_model_loaded,
    get_model_status,
)


# --------------------------------------------------
# ENVIRONMENT CONFIGURATION
# --------------------------------------------------

load_dotenv()

APP_NAME = "FitMirror AI Service"
APP_VERSION = "1.0.0"

ENVIRONMENT = os.getenv("ENVIRONMENT", "development")

# Load the model during startup when explicitly enabled.
LOAD_MODEL_ON_STARTUP = (
    os.getenv("VTON_LOAD_MODEL_ON_STARTUP", "false").lower()
    in {"true", "1", "yes"}
)

# Frontend origins allowed to access the service.
FRONTEND_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "FRONTEND_ORIGINS",
        "http://localhost:5500,http://127.0.0.1:5500"
    ).split(",")
    if origin.strip()
]


# --------------------------------------------------
# LOGGING CONFIGURATION
# --------------------------------------------------

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format=(
        "%(asctime)s | "
        "%(levelname)s | "
        "%(name)s | "
        "%(message)s"
    ),
)

logger = logging.getLogger("fitmirror-ai")


# --------------------------------------------------
# APPLICATION LIFECYCLE
# --------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Manage application startup and shutdown.
    """

    logger.info("Starting %s...", APP_NAME)

    # Initialize the model if configured.
    if LOAD_MODEL_ON_STARTUP:
        logger.info("Loading virtual try-on model...")

        try:
            await asyncio.to_thread(load_pipeline)
            logger.info("AI model loaded successfully.")

        except Exception:
            logger.exception("AI model initialization failed.")
            raise

    else:
        logger.warning(
            "Model startup loading is disabled. "
            "The service may not be ready for inference."
        )

    logger.info("%s started successfully.", APP_NAME)

    yield

    # Application shutdown
    logger.info("Shutting down %s...", APP_NAME)

    try:
        await asyncio.to_thread(unload_pipeline)
        logger.info("AI model unloaded successfully.")

    except Exception:
        logger.exception("Error while unloading AI model.")

    logger.info("%s stopped.", APP_NAME)


# --------------------------------------------------
# FASTAPI APPLICATION
# --------------------------------------------------

app = FastAPI(
    title=APP_NAME,
    description=(
        "AI-powered virtual clothing try-on service "
        "for FitMirror AI."
    ),
    version=APP_VERSION,
    lifespan=lifespan,
    docs_url="/docs" if ENVIRONMENT != "production" else None,
    redoc_url="/redoc" if ENVIRONMENT != "production" else None,
)


# --------------------------------------------------
# CORS CONFIGURATION
# --------------------------------------------------

app.add_middleware(
    CORSMiddleware,
    allow_origins=FRONTEND_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=[
        "Content-Type",
        "Authorization",
        "X-AI-Service-Secret",
    ],
)


# --------------------------------------------------
# REGISTER API ROUTES
# --------------------------------------------------

# Virtual try-on routes:
# POST /api/tryon
app.include_router(router)

# Health routes:
# GET /health
app.include_router(health_router)


# --------------------------------------------------
# ROOT ENDPOINT
# --------------------------------------------------

@app.get("/", tags=["General"])
async def root():
    """
    Basic API information.
    """

    return {
        "success": True,
        "message": "Welcome to FitMirror AI Service",
        "service": APP_NAME,
        "version": APP_VERSION,
        "environment": ENVIRONMENT,
        "documentation": (
            "/docs" if ENVIRONMENT != "production" else None
        ),
    }


# --------------------------------------------------
# READINESS ENDPOINT
# --------------------------------------------------

@app.get("/ready", tags=["Health"])
async def readiness_check():
    """
    Check whether the AI model is ready for inference.
    """

    loaded = is_model_loaded()

    response = {
        "success": loaded,
        "service": APP_NAME,
        "model_loaded": loaded,
    }

    if loaded:
        response["model_status"] = get_model_status()
        return response

    return JSONResponse(
        status_code=503,
        content={
            **response,
            "message": "AI model is not loaded yet.",
        },
    )


# --------------------------------------------------
# MODEL STATUS ENDPOINT
# --------------------------------------------------

@app.get("/model/status", tags=["Model"])
async def model_status():
    """
    Return information about the loaded AI model.
    """

    try:
        return {
            "success": True,
            "model_loaded": is_model_loaded(),
            "model": get_model_status(),
        }

    except Exception:
        logger.exception("Could not retrieve model status.")

        return JSONResponse(
            status_code=500,
            content={
                "success": False,
                "message": "Unable to retrieve model status.",
            },
        )


# --------------------------------------------------
# GLOBAL EXCEPTION HANDLER
# --------------------------------------------------

@app.exception_handler(Exception)
async def global_exception_handler(
    request: Request,
    exc: Exception
):
    """
    Handle unexpected application errors.
    """

    logger.exception(
        "Unexpected error on %s %s",
        request.method,
        request.url.path,
    )

    message = (
        str(exc)
        if ENVIRONMENT == "development"
        else "An internal server error occurred."
    )

    return JSONResponse(
        status_code=500,
        content={
            "success": False,
            "message": message,
        },
    )


# --------------------------------------------------
# APPLICATION ENTRY POINT
# --------------------------------------------------

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host=os.getenv("HOST", "127.0.0.1"),
        port=int(os.getenv("AI_SERVICE_PORT", "8000")),
        reload=ENVIRONMENT == "development",
        workers=1,
    )

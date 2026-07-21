from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.core.config import settings, validate_llm_provider_configuration
from app.core.logging import configure_logging

configure_logging()
validate_llm_provider_configuration()

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "Foundation API for the Test Case Accelerator platform. "
        "Domain capabilities are intentionally not implemented."
    ),
    debug=settings.debug,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(api_router)

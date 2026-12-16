"""ASGI entry point: ``uvicorn searchme_kb.api.app:app``."""

from .factory import create_app

app = create_app()

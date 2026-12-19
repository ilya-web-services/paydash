"""ASGI entrypoint for running Paydash with Uvicorn."""

from paydash.app import create_app

app = create_app()

"""Vercel Python Runtime entrypoint.

Vercel's `@vercel/python` builder detects an ASGI `app` object in a file
under `api/` and serves it as a serverless function. `vercel.json` routes
every path to this module so FastAPI's own router handles the whole API
surface (including /health, /docs, /metrics) exactly as it does locally.
"""

from app.main import app  # noqa: F401

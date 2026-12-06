"""Bridge service for ACE-Step Studio.

The upstream ACE-Step API is an asynchronous, single-worker service with no
library, no CORS and no durable task storage. This package adds the missing
layer: a small FastAPI app that submits tasks, polls them, stores results in
SQLite and serves audio to the browser.
"""

#!/usr/bin/env python3
"""
Run the API server from any directory.

Usage:
  python3 run.py
  python3 /path/to/campaignmind/backend/run.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

_BACKEND_ROOT = Path(__file__).resolve().parent

if __name__ == "__main__":
    os.chdir(_BACKEND_ROOT)
    if str(_BACKEND_ROOT) not in sys.path:
        sys.path.insert(0, str(_BACKEND_ROOT))

    import uvicorn

    # Watch `.env` as well as Python files. `load_dotenv` in `app/main.py` only runs on
    # import; if we only reloaded on `.py` changes, editing secrets would not restart the
    # worker and you'd keep seeing 503 "set ANTHROPIC_API_KEY or OPENAI_API_KEY".
    uvicorn.run(
        "app.main:app",
        host=os.environ.get("CAMPAIGNMIND_HOST", "127.0.0.1"),
        port=int(os.environ.get("CAMPAIGNMIND_PORT", "8001")),
        reload=True,
        reload_includes=["*.py", ".env"],
    )

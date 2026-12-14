"""Start Uvicorn after selecting the Windows event loop required by psycopg."""

import argparse
import asyncio
import sys

import uvicorn
from app.config import get_settings


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    if sys.platform == "win32" and get_settings().database_backend == "postgres":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    uvicorn.run("app.main:app", host="127.0.0.1", port=args.port, loop="none")


if __name__ == "__main__":
    main()

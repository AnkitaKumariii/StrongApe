"""Add or remove StrongApe demo data by hand.

    cd backend
    python -m scripts.demo_data seed     # add anything missing
    python -m scripts.demo_data remove   # delete all demo athletes and unused demo items

Uses DATABASE_URL from backend/.env, like the app. To stop demo data coming back on
the next start, also set SEED_DEMO_DATA=false.
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.core.database import AsyncSessionLocal  # noqa: E402
from app.core.migrations import run_migrations  # noqa: E402
import app.models  # noqa: E402,F401
from app.services.demo_seed import remove_demo_data, seed_demo_data  # noqa: E402


async def main(action: str) -> None:
    await run_migrations()
    async with AsyncSessionLocal() as db:
        if action == "seed":
            await seed_demo_data(db)
            print("Demo data added.")
        else:
            print("Removed:", await remove_demo_data(db))


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ("seed", "remove"):
        raise SystemExit("usage: python -m scripts.demo_data seed|remove")
    asyncio.run(main(sys.argv[1]))

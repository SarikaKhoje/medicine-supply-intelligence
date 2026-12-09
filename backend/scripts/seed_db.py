import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.logging_config import logger
from app.db.session import SessionLocal
from app.ml.synthetic_data import seed_database


def main() -> None:
    db = SessionLocal()
    try:
        stats = seed_database(db)
        logger.info("Database seeding finished: %s", stats)
    finally:
        db.close()


if __name__ == "__main__":
    main()

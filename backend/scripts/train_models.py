import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.logging_config import logger
from app.db.session import SessionLocal
from app.ml.pipeline import train_and_register_all_models
from app.ml.synthetic_data import seed_database


def main() -> None:
    db = SessionLocal()
    try:
        seed_database(db)
        result = train_and_register_all_models(db)
        logger.info("Training Summary:\n%s", json.dumps(result, indent=2))
    finally:
        db.close()


if __name__ == "__main__":
    main()

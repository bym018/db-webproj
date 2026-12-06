import os
from pathlib import Path

DB = dict(host=os.getenv("DB_HOST", "db"), port=os.getenv("DB_PORT", "5432"),
          dbname=os.getenv("DB_NAME", "voltgrid"), user=os.getenv("DB_USER", "voltgrid"),
          password=os.getenv("DB_PASSWORD"), connect_timeout=4)
DATABASE_DIR = Path(os.getenv("DATABASE_DIR", Path(__file__).resolve().parents[2] / "database"))
TIME_SCALE = max(1, int(os.getenv("TIME_SCALE", "1")))
RESERVATION_SECONDS = max(1, int(os.getenv("RESERVATION_SECONDS", "900")))

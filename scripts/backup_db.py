from datetime import datetime, timezone

from app.config import DATABASE_PATH, PROJECT_ROOT
from app.database import SQLiteDatabase


if __name__ == "__main__":
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    destination = PROJECT_ROOT / "data" / "backups" / f"app-{timestamp}.sqlite3"
    backup_path = SQLiteDatabase(DATABASE_PATH).backup(destination)
    print(f"Database backup created at {backup_path}")

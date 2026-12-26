from app.config import DATABASE_PATH
from app.database import SQLiteDatabase


if __name__ == "__main__":
    database = SQLiteDatabase(DATABASE_PATH)
    database.migrate()
    print(f"Database initialized at {DATABASE_PATH}")

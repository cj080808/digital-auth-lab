from sqlalchemy import inspect, select

from app.database import engine
from app.models import User


def main():
    from pathlib import Path

    path = engine.url.database
    if engine.dialect.name == "sqlite" and path and not engine.url.query and not Path(path).exists():
        raise SystemExit("Database not initialized. Check DATABASE_URL or start the backend once.")
    with engine.connect() as conn:
        if not inspect(conn).has_table(User.__tablename__):
            raise SystemExit("Users table not initialized. Check the backend database configuration.")
        names = conn.scalars(select(User.username).order_by(User.username)).all()
    print(f"Registered users: {len(names)}")
    for name in names:
        print(name)


if __name__ == "__main__":
    main()

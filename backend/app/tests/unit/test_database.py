"""The SQLite default must behave like Postgres: cascades, time zones, simultaneous writers."""

from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.db.base import Base, make_engine
from backend.app.db.models import ApiKey, User


def test_sqlite_file_cascades_keeps_utc_and_takes_simultaneous_writes(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path / 'p.db'}")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        user = User(email="a@example.com", display_name="a", auth_provider="local", role="member")
        db.add(user)
        db.commit()
        user_id = user.id

    def add_key(i):
        with Session(engine) as db:
            db.add(ApiKey(user_id=user_id, name=f"k{i}", key_hash=f"h{i}", prefix="p"))
            db.commit()

    with ThreadPoolExecutor(40) as pool:
        list(pool.map(add_key, range(200)))

    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(ApiKey)) == 200
        assert db.get(User, user_id).created_at.utcoffset().total_seconds() == 0
        db.execute(User.__table__.delete().where(User.id == user_id))
        db.commit()
        assert db.scalar(select(func.count()).select_from(ApiKey)) == 0

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

BACKEND = Path(__file__).resolve().parents[3]


def test_upgrade_head_seeds_am_presets_and_downgrade_base_works(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'm.db'}"
    from backend.app.support import globals as g

    monkeypatch.setattr(g, "database_url", url)  # alembic/env.py reads it via app.support.globals
    import sys

    monkeypatch.syspath_prepend(str(BACKEND))
    for name in [n for n in sys.modules if n == "app" or n.startswith("app.")]:
        monkeypatch.delitem(sys.modules, name)  # env.py imports `app...`; make it see the patched value
    monkeypatch.setenv("DATABASE_URL", url)
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    cfg.set_main_option("sqlalchemy.url", url)

    command.upgrade(cfg, "head")
    engine = create_engine(url)
    with engine.connect() as c:
        names = {r[0] for r in c.execute(text("select name from materials where visibility = 'public'"))}
        assert names == {"PLA", "PETG", "ABS"}
    command.downgrade(cfg, "base")
    with engine.connect() as c:
        assert not c.execute(text("select name from sqlite_master where name = 'materials'")).all()

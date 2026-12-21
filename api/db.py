"""Database connection. Everything else imports `engine` or `SessionLocal` from here."""
import os

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

load_dotenv()

url = os.environ.get("DATABASE_URL", "postgresql://twiggy:twiggy@localhost:5433/twiggy")
# Neon gives a plain postgresql:// URL; SQLAlchemy needs the driver name in it.
url = url.replace("postgresql://", "postgresql+psycopg://", 1)

# pool_pre_ping replaces connections that died while Neon was suspended.
# hide_parameters keeps emails, password hashes and messages out of the log when a query fails.
engine = create_engine(url, pool_pre_ping=True, hide_parameters=True)
SessionLocal = sessionmaker(engine, expire_on_commit=False)

import os
import logging
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

logger = logging.getLogger("db")
logging.basicConfig(level=logging.INFO)

# Load local .env file if it exists
def load_env():
    for path in [".env", "../.env", "../../.env"]:
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if line and not line.startswith("#") and "=" in line:
                            k, v = line.split("=", 1)
                            key = k.strip()
                            if key not in os.environ:
                                os.environ[key] = v.strip()
                logger.info(f"Loaded environment variables from {path}")
                break
            except Exception as e:
                logger.warning(f"Failed to read env file: {e}")

load_env()

DATABASE_URL = os.getenv("DATABASE_URL")
IS_SQLITE = False

if not DATABASE_URL:
    DATABASE_URL = "sqlite:///./gis_local.db"
    IS_SQLITE = True
    logger.info("DATABASE_URL not set. Using local SQLite: gis_local.db")
else:
    # Test connection and verify PostGIS extension availability
    try:
        # Short timeout to avoid long hangs
        temp_engine = create_engine(DATABASE_URL, connect_args={'connect_timeout': 3})
        from sqlalchemy import text
        with temp_engine.connect() as conn:
            # Explicitly verify if PostGIS is available on the target system
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS postgis;"))
        logger.info("Successfully connected to PostgreSQL database with PostGIS support.")
    except Exception as e:
        logger.warning(f"PostgreSQL connection failed or PostGIS is missing: {e}. Falling back to SQLite: gis_local.db")
        DATABASE_URL = "sqlite:///./gis_local.db"
        IS_SQLITE = True

# Create engine
if IS_SQLITE:
    engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
else:
    engine = create_engine(
        DATABASE_URL,
        pool_size=10,
        max_overflow=20,
        pool_recycle=300,
        pool_pre_ping=True
    )

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

# Dependency to get db session in endpoints
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

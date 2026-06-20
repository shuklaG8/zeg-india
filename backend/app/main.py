import logging
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.db import Base, engine, SessionLocal
from app.api.endpoints import router as api_router
from app.utils.seeder import seed_database

# Configure logger
logger = logging.getLogger("main")
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)

app = FastAPI(
    title="Buildable Land Analysis API",
    description="Production-grade GIS spatial engine for calculating buildable parcel areas.",
    version="1.0.0"
)

# CORS configuration to allow local web development interface communication
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # For development, allow all. In production, restrict to domain.
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register API endpoints under /api prefix
app.include_router(api_router, prefix="/api")

@app.on_event("startup")
def startup_event():
    logger.info("Starting up FastAPI application...")
    logger.info("Ensuring database tables are initialized...")
    # Create tables if they do not exist
    Base.metadata.create_all(bind=engine)
    
    # Run database seeder
    db = SessionLocal()
    try:
        seed_database(db)
    except Exception as e:
        logger.error(f"Error seeding database on startup: {e}", exc_info=True)
    finally:
        db.close()

@app.get("/")
def read_root():
    return {
        "message": "Welcome to the Buildable Land Analysis API",
        "documentation": "/docs",
        "health": "/api/health"
    }

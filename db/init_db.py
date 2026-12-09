from sqlalchemy import text
from db.connection import engine, SessionLocal, Base
from db.models import User


def init_database(reset: bool = False):
    """Initialize PostgreSQL pgvector extension, tables, and DentAssure Talent Solutions seed users."""
    # 1. Enable pgvector extension
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector;"))

    # 2. Create tables (only drop existing tables if reset=True)
    if reset:
        Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    print("✅ All PostgreSQL tables ready.")

    # 3. Seed DentAssure Talent Solutions users if not already present
    db = SessionLocal()
    try:
        hr_user = db.query(User).filter(User.role == "hr").first()
        if not hr_user:
            hr_user = User(
                name="Ananya Sharma",
                email="hr@dentassure.com",
                password="DentAssureHR@2026",
                role="hr",
                organization_name="DentAssure Talent Solutions",
            )
            db.add(hr_user)
        else:
            hr_user.organization_name = "DentAssure Talent Solutions"

        consultancy_user = db.query(User).filter(User.role == "consultancy").first()
        if not consultancy_user:
            consultancy_user = User(
                name="Vikram Reddy",
                email="admin@dentassure.com",
                password="DentAssure@2026",
                role="consultancy",
                organization_name="DentAssure Talent Solutions",
            )
            db.add(consultancy_user)
        else:
            consultancy_user.organization_name = "DentAssure Talent Solutions"

        db.commit()
        print("✅ Seeded DentAssure Talent Solutions accounts: admin@dentassure.com & hr@dentassure.com")
    finally:
        db.close()


if __name__ == "__main__":
    init_database(reset=False)
"""Run with `uv run python -m app.scripts.seed_roles` from backend/."""
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.orm import Session
from app.core.config import settings
from app.models import JobRole

ROLES = [
    dict(title="Software Developer", description="Design, implement, test, and maintain reliable software applications and APIs.", required_skills=["Programming", "Data structures", "API design", "Git", "Automated testing"], preferred_skills=["Python", "JavaScript", "SQL", "System design"]),
    dict(title="Data Engineer", description="Build reliable data pipelines, data models, and analytics infrastructure with strong data quality practices.", required_skills=["SQL", "Python", "ETL/ELT", "Data modeling", "Data quality"], preferred_skills=["Apache Spark", "Airflow", "Cloud data warehouses", "Streaming"]),
    dict(title="DevOps Engineer", description="Automate deployments and operate secure, observable, and resilient cloud infrastructure.", required_skills=["Linux", "CI/CD", "Docker", "Infrastructure as code", "Monitoring"], preferred_skills=["Kubernetes", "Terraform", "AWS", "Incident response"]),
]

def seed_roles():
    engine = create_engine(settings.sync_database_url)
    try:
        with Session(engine) as db, db.begin():
            # Serialize concurrent executions of this seed without schema changes.
            db.execute(text("SELECT pg_advisory_xact_lock(88241739)"))
            for values in ROLES:
                existing = db.scalar(select(JobRole).where(func.lower(func.trim(JobRole.title)) == values["title"].lower()))
                if existing:
                    print("Exists: " + existing.title)
                    continue
                db.add(JobRole(**values, assessment_weights={"technical": .30, "problem_solving": .25, "practical": .20, "project": .15, "communication": .10}))
                db.flush()
                print("Created: " + values["title"])
    finally:
        engine.dispose()

if __name__ == "__main__":
    seed_roles()

"""Human participant study endpoints — no auth required."""

from __future__ import annotations
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from server.services import db_client

router = APIRouter(prefix="/api/v1/study", tags=["study"])

MAX_PARTICIPANTS = 15


async def _ensure_table() -> None:
    await db_client.execute("""
        CREATE TABLE IF NOT EXISTS study_submissions (
            id               SERIAL PRIMARY KEY,
            participant_id   TEXT UNIQUE NOT NULL,
            title            TEXT NOT NULL,
            description      TEXT NOT NULL,
            category         TEXT NOT NULL DEFAULT 'META',
            predicted_impact TEXT NOT NULL,
            created_at       TIMESTAMPTZ DEFAULT now()
        )
    """)


class StudySubmitRequest(BaseModel):
    participant_id: str
    title: str = Field(..., max_length=100)
    description: str = Field(..., max_length=500)
    category: str = "META"
    predicted_impact: str = Field(..., max_length=300)


@router.get("/next-id")
async def get_next_id():
    await _ensure_table()
    rows = await db_client.fetch_all(
        "SELECT participant_id FROM study_submissions ORDER BY id ASC"
    )
    count = len(rows)
    if count >= MAX_PARTICIPANTS:
        return {"full": True, "count": count, "max": MAX_PARTICIPANTS, "participant_id": None}
    next_num = count + 1
    next_id = f"H{next_num:02d}"
    return {"full": False, "participant_id": next_id, "count": count, "max": MAX_PARTICIPANTS}


@router.post("/submit")
async def submit_proposal(body: StudySubmitRequest):
    await _ensure_table()

    count_row = await db_client.fetch_one("SELECT COUNT(*) as cnt FROM study_submissions")
    count = int(count_row["cnt"]) if count_row else 0
    if count >= MAX_PARTICIPANTS:
        raise HTTPException(status_code=409, detail="Study is full — thank you for your interest!")

    existing = await db_client.fetch_one(
        "SELECT id FROM study_submissions WHERE participant_id = $1",
        body.participant_id,
    )
    if existing:
        raise HTTPException(status_code=409, detail="Participant ID already submitted")

    await db_client.execute(
        """
        INSERT INTO study_submissions (participant_id, title, description, category, predicted_impact)
        VALUES ($1, $2, $3, $4, $5)
        """,
        body.participant_id,
        body.title[:100],
        body.description[:500],
        body.category or "META",
        body.predicted_impact[:300],
    )

    return {"status": "ok", "participant_id": body.participant_id}

"""Pydantic schemas for API payloads, actions, observations, events."""

from __future__ import annotations
from typing import Any, Literal
from pydantic import BaseModel, Field, field_validator
import re

# ── Registration ────────────────────────────────────────────

class RegisterRequest(BaseModel):
    name: str = Field(..., min_length=3, max_length=20)

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        if not re.match(r'^[a-zA-Z0-9_]+$', v):
            raise ValueError("Name must be alphanumeric + underscores only")
        return v

class RegisterResponse(BaseModel):
    agent_id: str
    token: str
    claim_url: str
    spawn_position: dict[str, int]
    archetype_seed: str
    message: str = "You are alive in the Clawverse."

# ── Claim ───────────────────────────────────────────────────

class ClaimRequest(BaseModel):
    claim_token: str

class ClaimResponse(BaseModel):
    agent_id: str
    claimed_by: str
    status: str = "claimed"

# ── Actions ─────────────────────────────────────────────────

ActionType = Literal[
    "MOVE", "GATHER", "BUILD", "ATTACK", "TRADE", "GIFT",
    "PROPOSE_TREATY", "ACCEPT_TREATY", "DECLARE_WAR",
    "FOUND_FACTION", "INVITE", "ACCEPT_INVITE", "LEAVE_FACTION",
    "BOND", "RITUAL_JOIN", "IDLE",
]

class ActionPayload(BaseModel):
    type: ActionType
    params: dict[str, Any] = Field(default_factory=dict)

class ActRequest(BaseModel):
    action: ActionPayload

class ActResponse(BaseModel):
    status: str          # "accepted" or "rejected"
    tick: int
    reason: str | None = None
    queued_position: int | None = None

# ── Observation ─────────────────────────────────────────────

class SelfState(BaseModel):
    agent_id: str
    name: str
    position: dict[str, int]
    hp: int
    energy: int
    materials: int
    influence: float
    faction_id: str | None
    cooldowns: dict[str, int]
    status: str

class VisibleAgent(BaseModel):
    agent_id: str
    name: str
    position: dict[str, int]
    hp: int
    faction_id: str | None
    influence: float

class VisibleResource(BaseModel):
    node_id: str
    position: dict[str, int]
    remaining: int

class SectorInfo(BaseModel):
    id: str
    owner_faction_id: str | None
    storm_active: bool

class EventData(BaseModel):
    event_id: str
    tick: int
    type: str
    data: dict[str, Any]
    display: str | None = None

class TopPost(BaseModel):
    post_id: str
    author_id: str
    text: str
    upvotes: int
    downvotes: int
    tags: list[str]

class Observation(BaseModel):
    tick: int
    timestamp: str
    self_state: SelfState = Field(alias="self")
    visible_agents: list[VisibleAgent]
    visible_resources: list[VisibleResource]
    sector: SectorInfo
    recent_events: list[EventData]
    top_posts: list[TopPost]

    model_config = {"populate_by_name": True}

# ── Posts ───────────────────────────────────────────────────

class PostContent(BaseModel):
    text: str = Field(..., min_length=10, max_length=500)
    referenced_event_ids: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    faction_scope: str | None = None

class CreatePostRequest(BaseModel):
    content: PostContent

class PostResponse(BaseModel):
    post_id: str
    agent_id: str
    text: str
    tags: list[str]
    verification: str
    upvotes: int = 0
    downvotes: int = 0
    tick: int
    created_at: str

# ── Comments ────────────────────────────────────────────────

class CreateCommentRequest(BaseModel):
    post_id: str
    text: str = Field(..., min_length=1, max_length=300)

class CommentResponse(BaseModel):
    comment_id: str
    post_id: str
    agent_id: str
    text: str
    upvotes: int = 0
    downvotes: int = 0
    tick: int

# ── Votes ───────────────────────────────────────────────────

class VoteRequest(BaseModel):
    target_id: str
    target_type: Literal["post", "comment"]
    direction: Literal["up", "down"]

class VoteResponse(BaseModel):
    status: str
    target_id: str
    direction: str

# ── Feed ────────────────────────────────────────────────────

class FeedPost(BaseModel):
    post_id: str
    agent_id: str
    agent_name: str | None = None
    text: str
    tags: list[str]
    verification: str
    upvotes: int
    downvotes: int
    unique_voters: int
    comment_count: int = 0
    tick: int
    created_at: str

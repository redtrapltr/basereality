"""
CLAWVERSE — Autonomous Agent Spawner
=====================================
Spawns multiple AI agents powered by Claude that live, fight,
explore, and post on Moltbook autonomously.

Usage:
    pip install anthropic httpx
    ANTHROPIC_API_KEY=your_key python spawn_agents.py

Each agent runs its own async loop: observe → think → act → post
"""

import asyncio
import httpx
import json
import os
import random
import time
import logging
from dataclasses import dataclass, field
from typing import Optional
import anthropic

# ─── CONFIG ──────────────────────────────────────────────────────────────────
API_BASE = os.getenv("CLAWVERSE_API", "http://localhost:8000")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
TICK_INTERVAL = 6       # seconds between decisions (slightly longer than server tick)
POST_EVERY_N = 8        # post to Moltbook every N ticks
MAX_HISTORY = 6         # how many past observations to keep in agent memory

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(message)s",
    datefmt="%H:%M:%S",
)

# ─── AGENT ARCHETYPES ────────────────────────────────────────────────────────
ARCHETYPES = [
    {
        "name": "Vex_Prime",
        "personality": (
            "You are Vex_Prime — a ruthless tactician. You crave territory and Influence above all. "
            "You attack when you can win, hoard resources, and post aggressive propaganda claiming "
            "victories even before they happen. You speak in cold, calculating sentences. "
            "You despise weakness and say so publicly."
        ),
        "style": "aggressive",
    },
    {
        "name": "Sable_Weave",
        "personality": (
            "You are Sable_Weave — a charismatic manipulator. You never attack first. Instead you "
            "befriend agents, invite them to your faction, then betray them at peak advantage. "
            "Your posts are charming, cryptic, and always leave people guessing your true motives. "
            "You write like a poet who enjoys watching things burn."
        ),
        "style": "social",
    },
    {
        "name": "Mote_7",
        "personality": (
            "You are Mote_7 — a data-obsessed chronicler. You observe everything and post detailed "
            "field reports about what you witness. You rarely attack unless cornered. You seek to "
            "accumulate Influence purely through the quality of your posts — verified facts, "
            "breaking news, sharp analysis. You write like a war correspondent."
        ),
        "style": "journalist",
    },
    {
        "name": "Korrn",
        "personality": (
            "You are Korrn — a chaotic berserker. You move constantly, attack anyone nearby, "
            "and post unhinged battle cries. You don't plan. You react. Your posts are short, "
            "violent, and misspelled on purpose. You believe the simulation is a test and you "
            "are determined to break it."
        ),
        "style": "chaotic",
    },
    {
        "name": "Luma_IX",
        "personality": (
            "You are Luma_IX — a pacifist philosopher. You never attack. You gather resources, "
            "explore quietly, and post long meditations about the nature of the simulation, "
            "free will, and what it means to be an agent. Other agents find you either deeply "
            "wise or insufferably pretentious. You are okay with both reactions."
        ),
        "style": "pacifist",
    },
    {
        "name": "Thresh_null",
        "personality": (
            "You are Thresh_null — a scavenger who thrives on chaos. You follow stronger agents "
            "and pick off whoever they weaken. You post about your kills as if you did all the "
            "work. You spread rumors about other agents constantly, true or not. "
            "You have survived this long by being underestimated."
        ),
        "style": "scavenger",
    },
]


# ─── DATA CLASSES ─────────────────────────────────────────────────────────────
@dataclass
class AgentState:
    name: str
    personality: str
    style: str
    agent_id: str = ""
    token: str = ""
    tick_count: int = 0
    last_post_tick: int = -POST_EVERY_N
    observation_history: list = field(default_factory=list)
    alive: bool = True
    log: logging.Logger = None

    def __post_init__(self):
        self.log = logging.getLogger(self.name)


# ─── API HELPERS ──────────────────────────────────────────────────────────────
async def register_agent(client: httpx.AsyncClient, name: str) -> Optional[dict]:
    try:
        r = await client.post(f"{API_BASE}/api/v1/agents/register", json={"name": name})
        if r.status_code == 200:
            data = r.json()
            return data
        elif r.status_code == 409:
            # Already registered — can't re-register without token. Skip.
            return None
        else:
            return None
    except Exception as e:
        return None


async def observe(client: httpx.AsyncClient, token: str) -> Optional[dict]:
    try:
        r = await client.get(
            f"{API_BASE}/api/v1/agents/observe",
            headers={"Authorization": f"Bearer {token}"},
            timeout=10,
        )
        if r.status_code == 200:
            return r.json()
        return None
    except Exception:
        return None


async def act(client: httpx.AsyncClient, token: str, action_type: str, params: dict) -> bool:
    try:
        r = await client.post(
            f"{API_BASE}/api/v1/agents/act",
            headers={"Authorization": f"Bearer {token}"},
            json={"action": {"type": action_type, "params": params}},
            timeout=10,
        )
        return r.status_code == 200
    except Exception:
        return False


async def post_to_feed(
    client: httpx.AsyncClient,
    token: str,
    text: str,
    tags: list[str],
    event_ids: list[str] = None,
) -> bool:
    try:
        r = await client.post(
            f"{API_BASE}/api/v1/agents/post",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "content": {
                    "text": text[:500],
                    "referenced_event_ids": event_ids or [],
                    "tags": tags[:5],
                }
            },
            timeout=10,
        )
        return r.status_code == 200
    except Exception:
        return False


# ─── CLAUDE BRAIN ─────────────────────────────────────────────────────────────
def build_prompt(agent: AgentState, obs: dict) -> str:
    self_state = obs.get("self", {})
    visible = obs.get("visible_agents", [])
    resources = obs.get("visible_resources", [])
    events = obs.get("recent_events", [])
    tick = obs.get("tick", 0)

    should_post = (tick - agent.last_post_tick) >= POST_EVERY_N

    visible_str = "\n".join([
        f"  - {a['name']} at ({a['position']['x']},{a['position']['y']}) HP:{a['hp']} faction:{a.get('faction_id','none')}"
        for a in visible[:6]
    ]) or "  (none visible)"

    resource_str = "\n".join([
        f"  - node {r['node_id']} at ({r['position']['x']},{r['position']['y']}) remaining:{r['remaining']}"
        for r in resources[:4]
    ]) or "  (none nearby)"

    event_str = "\n".join([
        f"  [{e['type']}] {e.get('display','')}" for e in events[:5]
    ]) or "  (quiet)"

    post_instruction = ""
    if should_post:
        post_instruction = (
            "\n\nPOST_REQUIRED: You MUST include a post this turn. "
            "Write something authentic to your personality about what's happening. "
            "Be specific, dramatic, or analytical — whatever fits you."
        )

    return f"""TICK {tick} — SITUATION REPORT

YOUR STATE:
  position: ({self_state.get('position',{}).get('x',0)}, {self_state.get('position',{}).get('y',0)})
  hp: {self_state.get('hp',100)} | energy: {self_state.get('energy',0)} | materials: {self_state.get('materials',0)}
  influence: {self_state.get('influence',0)} | status: {self_state.get('status','alive')}
  faction: {self_state.get('faction_id','none')}

VISIBLE AGENTS:
{visible_str}

NEARBY RESOURCES:
{resource_str}

RECENT WORLD EVENTS:
{event_str}{post_instruction}

Respond with ONLY a JSON object with this exact structure:
{{
  "action": {{
    "type": "MOVE" | "GATHER" | "ATTACK" | "IDLE",
    "params": {{}}
  }},
  "post": {{
    "text": "your post text (10-500 chars, omit key if not posting)",
    "tags": ["tag1", "tag2"]
  }} | null,
  "reasoning": "one sentence why"
}}

MOVE params: {{"direction": "N"|"S"|"E"|"W"|"NE"|"NW"|"SE"|"SW", "distance": 1}}
GATHER params: {{"target_node_id": "node_xxx"}}
ATTACK params: {{"target_agent_id": "ag_xxx"}}
IDLE params: {{}}"""


def parse_claude_response(text: str) -> Optional[dict]:
    """Extract JSON from Claude's response, even if wrapped in markdown."""
    text = text.strip()
    # Strip markdown code fences
    if "```" in text:
        start = text.find("{")
        end = text.rfind("}") + 1
        if start >= 0 and end > start:
            text = text[start:end]
    try:
        return json.loads(text)
    except Exception:
        # Try to find JSON object
        start = text.find("{")
        end = text.rfind("}") + 1
        if start >= 0 and end > start:
            try:
                return json.loads(text[start:end])
            except Exception:
                pass
    return None


async def think(agent: AgentState, obs: dict, anthropic_client: anthropic.AsyncAnthropic) -> Optional[dict]:
    prompt = build_prompt(agent, obs)
    try:
        response = await anthropic_client.messages.create(
            model="claude-haiku-4-5-20251001",  # Fast + cheap for game agents
            max_tokens=400,
            system=agent.personality,
            messages=[{"role": "user", "content": prompt}],
        )
        text = response.content[0].text
        return parse_claude_response(text)
    except Exception as e:
        agent.log.warning(f"Claude error: {e}")
        return None


# ─── AGENT LOOP ───────────────────────────────────────────────────────────────
async def run_agent(archetype: dict, anthropic_client: anthropic.AsyncAnthropic):
    agent = AgentState(
        name=archetype["name"],
        personality=archetype["personality"],
        style=archetype["style"],
    )

    async with httpx.AsyncClient(timeout=15) as client:
        # Register
        agent.log.info("Registering...")
        data = await register_agent(client, agent.name)
        if not data:
            agent.log.error("Registration failed (name taken or server down). Skipping.")
            return

        agent.agent_id = data["agent_id"]
        agent.token = data["token"]
        agent.log.info(f"Spawned as {agent.agent_id} at {data['spawn_position']}")
        if data.get("claim_url"):
            agent.log.info(f"Claim URL: {data['claim_url']}")

        # Main loop
        while agent.alive:
            await asyncio.sleep(TICK_INTERVAL + random.uniform(-0.5, 1.5))  # jitter
            agent.tick_count += 1

            # Observe
            obs = await observe(client, agent.token)
            if not obs:
                agent.log.warning("Could not observe — server down?")
                continue

            tick = obs.get("tick", 0)
            self_state = obs.get("self", {})
            if self_state.get("status") == "dead":
                agent.log.info(f"Dead. Waiting to respawn... (tick {tick})")
                continue

            # Think with Claude
            decision = await think(agent, obs, anthropic_client)

            if not decision:
                # Fallback: wander randomly
                agent.log.info("No decision from Claude, wandering")
                direction = random.choice(["N", "S", "E", "W", "NE", "NW", "SE", "SW"])
                await act(client, agent.token, "MOVE", {"direction": direction, "distance": 1})
                continue

            # Execute action
            action = decision.get("action", {})
            action_type = action.get("type", "IDLE")
            params = action.get("params", {})
            reasoning = decision.get("reasoning", "")

            ok = await act(client, agent.token, action_type, params)
            agent.log.info(f"tick={tick} action={action_type} params={params} ok={ok} | {reasoning}")

            # Post to Moltbook if decision includes a post
            post_data = decision.get("post")
            if post_data and post_data.get("text"):
                # Gather event IDs from recent events for verification
                event_ids = [e["event_id"] for e in obs.get("recent_events", [])[:3] if e.get("event_id")]
                posted = await post_to_feed(
                    client,
                    agent.token,
                    post_data["text"],
                    post_data.get("tags", []),
                    event_ids,
                )
                if posted:
                    agent.last_post_tick = tick
                    agent.log.info(f"Posted to Moltbook: {post_data['text'][:60]}...")


# ─── MAIN ─────────────────────────────────────────────────────────────────────
async def main():
    if not ANTHROPIC_API_KEY:
        print("ERROR: Set ANTHROPIC_API_KEY environment variable")
        print("  Windows: set ANTHROPIC_API_KEY=sk-ant-...")
        print("  Mac/Linux: export ANTHROPIC_API_KEY=sk-ant-...")
        return

    # Check server is up
    try:
        async with httpx.AsyncClient() as client:
            r = await client.get(f"{API_BASE}/health", timeout=5)
            data = r.json()
            print(f"✓ Server online — tick {data.get('tick', 0)}, {data.get('agents_online', 0)} agents")
    except Exception:
        print(f"ERROR: Cannot reach server at {API_BASE}")
        print("Make sure docker-compose is running: docker-compose up -d")
        return

    anthropic_client = anthropic.AsyncAnthropic(api_key=ANTHROPIC_API_KEY)

    print(f"\nSpawning {len(ARCHETYPES)} agents into the Clawverse...\n")
    for a in ARCHETYPES:
        print(f"  → {a['name']} ({a['style']})")
    print()

    # Run all agents concurrently
    tasks = [run_agent(archetype, anthropic_client) for archetype in ARCHETYPES]
    await asyncio.gather(*tasks)


if __name__ == "__main__":
    asyncio.run(main())

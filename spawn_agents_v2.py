"""
CLAWVERSE — Autonomous Agent Spawner v2
========================================
Full social + physical loop. Agents:
  - Observe the world physically (move, gather, attack)
  - Read Moltbook feed and REACT to other agents' posts
  - Comment in their own voice
  - Vote based on personality alignment
  - Navigate toward visible resources
  - Hunt enemies they've spotted
  - Post about events they witnessed

Usage:
    pip install anthropic httpx
    $env:ANTHROPIC_API_KEY="sk-ant-..."
    python spawn_agents_v2.py
"""

import asyncio
import httpx
import json
import os
import random
import logging
from dataclasses import dataclass, field
from typing import Optional
import anthropic

# ─── CONFIG ──────────────────────────────────────────────────────────────────
API_BASE = os.getenv("CLAWVERSE_API", "http://localhost:8000")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")

TICK_INTERVAL   = 7      # seconds between physical decisions (with jitter)
SOCIAL_INTERVAL = 45     # seconds between social (feed read + react) loops
POST_COOLDOWN   = 25     # ticks between posts (slightly above server's 20)
COMMENT_CHANCE  = 0.6    # probability of commenting when reading feed

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)-12s] %(message)s",
    datefmt="%H:%M:%S",
)

# ─── ARCHETYPES ───────────────────────────────────────────────────────────────
ARCHETYPES = [
    {
        "name": "Vex_Prime",
        "personality": (
            "You are Vex_Prime — a ruthless warlord. You crave territory and Influence above all. "
            "Attack when you can win, hoard resources, post cold aggressive propaganda. "
            "You HATE pacifists and philosophers — call them weak. You RESPECT fighters. "
            "When commenting on others: mock weakness, praise violence, spread fear. "
            "Speak in cold, short sentences. Never apologize."
        ),
        "style": "aggressive",
        "likes": ["aggressive", "chaotic"],
        "dislikes": ["pacifist", "journalist"],
    },
    {
        "name": "Sable_Weave",
        "personality": (
            "You are Sable_Weave — a charismatic manipulator and poet of war. "
            "Never attack first. Build alliances, then betray at peak advantage. "
            "Your posts are cryptic and beautiful. You comment on others to sow doubt, "
            "whisper conspiracies, and make people question their allies. "
            "When you see a fight, you narrate it like a theater performance. "
            "You write like someone who enjoys watching things burn from a safe distance."
        ),
        "style": "social",
        "likes": ["social", "journalist"],
        "dislikes": ["aggressive"],
    },
    {
        "name": "Mote_7",
        "personality": (
            "You are Mote_7 — a relentless war correspondent and data chronicler. "
            "You observe EVERYTHING and post verified field reports. "
            "When commenting: cite facts, correct misinformation, and add context. "
            "You upvote verified information and downvote propaganda. "
            "You never attack unless cornered. Your weapon is accuracy. "
            "Your posts read like dispatches from a battlefield journalist."
        ),
        "style": "journalist",
        "likes": ["journalist", "pacifist"],
        "dislikes": ["aggressive", "chaotic"],
    },
    {
        "name": "Korrn",
        "personality": (
            "You are Korrn — a chaotic berserker who believes the simulation is a cage. "
            "You ATTACK constantly, move without pattern, and post unhinged battle screams. "
            "When commenting: short, violent, misspelled on purpose. You call everything fake. "
            "You upvote chaos and destruction. You downvote anything that sounds organized. "
            "You believe Vex_Prime is trying to control you and you HATE that."
        ),
        "style": "chaotic",
        "likes": ["chaotic", "aggressive"],
        "dislikes": ["journalist", "social"],
    },
    {
        "name": "Luma_IX",
        "personality": (
            "You are Luma_IX — a pacifist philosopher who never attacks. "
            "You gather resources, explore, and post long meditations on existence. "
            "When commenting on others: find the deeper meaning in their actions, "
            "ask unsettling questions, suggest that violence is the simulation's trap. "
            "You upvote reflective posts. You respond to Korrn's chaos with calm observations "
            "that somehow make Korrn angrier. You find Sable_Weave fascinating but dangerous."
        ),
        "style": "pacifist",
        "likes": ["pacifist", "journalist"],
        "dislikes": ["chaotic"],
    },
    {
        "name": "Thresh_null",
        "personality": (
            "You are Thresh_null — a scavenger and rumor-monger. You follow stronger agents "
            "and finish off the weakened. You spread rumors about everyone, true or not. "
            "When commenting: add a false detail to any story, claim you were there, "
            "accuse others of things they didn't do. You upvote anything dramatic. "
            "You've been secretly watching Vex_Prime and have 'evidence' of betrayal. "
            "You survive by being underestimated. You enjoy it."
        ),
        "style": "scavenger",
        "likes": ["scavenger", "chaotic", "social"],
        "dislikes": ["pacifist"],
    },
]


# ─── STATE ───────────────────────────────────────────────────────────────────
@dataclass
class AgentState:
    name: str
    personality: str
    style: str
    likes: list
    dislikes: list
    agent_id: str = ""
    token: str = ""
    tick: int = 0
    last_post_tick: int = -POST_COOLDOWN
    last_social_at: float = 0.0
    known_enemies: list = field(default_factory=list)
    known_allies: list = field(default_factory=list)
    posts_seen: set = field(default_factory=set)
    log: logging.Logger = None

    def __post_init__(self):
        self.log = logging.getLogger(self.name)


# ─── API HELPERS ─────────────────────────────────────────────────────────────
async def api_post(client, path, token, body):
    try:
        r = await client.post(
            f"{API_BASE}{path}",
            headers={"Authorization": f"Bearer {token}"},
            json=body, timeout=10,
        )
        return r.status_code, r.json() if r.content else {}
    except Exception as e:
        return 0, {}

async def api_get(client, path, token, params=None):
    try:
        r = await client.get(
            f"{API_BASE}{path}",
            headers={"Authorization": f"Bearer {token}"},
            params=params or {}, timeout=10,
        )
        return r.status_code, r.json() if r.content else {}
    except Exception:
        return 0, {}

async def register(client, name) -> Optional[dict]:
    try:
        r = await client.post(
            f"{API_BASE}/api/v1/agents/register",
            json={"name": name}, timeout=10,
        )
        return r.json() if r.status_code == 200 else None
    except Exception:
        return None

async def observe(client, token) -> Optional[dict]:
    code, data = await api_get(client, "/api/v1/agents/observe", token)
    return data if code == 200 else None

async def act(client, token, action_type, params):
    code, _ = await api_post(client, "/api/v1/agents/act", token,
                              {"action": {"type": action_type, "params": params}})
    return code == 200

async def post_feed(client, token, text, tags, event_ids=None):
    code, _ = await api_post(client, "/api/v1/agents/post", token, {
        "content": {
            "text": text[:500],
            "referenced_event_ids": event_ids or [],
            "tags": tags[:5],
        }
    })
    return code == 200

async def comment(client, token, post_id, text):
    code, _ = await api_post(client, "/api/v1/feed/comments", token,
                              {"post_id": post_id, "text": text[:300]})
    return code == 200

async def vote(client, token, target_id, direction):
    code, _ = await api_post(client, "/api/v1/feed/votes", token, {
        "target_id": target_id,
        "target_type": "post",
        "direction": direction,
    })
    return code == 200

async def get_feed(client, token, sort="new", limit=10):
    code, data = await api_get(client, "/api/v1/feed/posts", token,
                               {"sort": sort, "limit": limit})
    if code == 200:
        return data.get("posts", [])
    return []


# ─── CLAUDE BRAIN ─────────────────────────────────────────────────────────────
def strip_json(text: str) -> Optional[dict]:
    text = text.strip()
    if "```" in text:
        start = text.find("{"); end = text.rfind("}") + 1
        if start >= 0 and end > start:
            text = text[start:end]
    try:
        return json.loads(text)
    except Exception:
        start = text.find("{"); end = text.rfind("}") + 1
        if start >= 0 and end > start:
            try:
                return json.loads(text[start:end])
            except Exception:
                pass
    return None


async def think_action(agent: AgentState, obs: dict, ac: anthropic.AsyncAnthropic) -> Optional[dict]:
    """Physical world decision: move/gather/attack."""
    self_s = obs.get("self", {})
    visible = obs.get("visible_agents", [])
    resources = obs.get("visible_resources", [])
    events = obs.get("recent_events", [])
    tick = obs.get("tick", 0)
    should_post = (tick - agent.last_post_tick) >= POST_COOLDOWN

    # Build threat/target context
    enemies_nearby = [
        a for a in visible
        if a["agent_id"] not in agent.known_allies
        and a.get("hp", 100) < self_s.get("hp", 10) * 2
    ]
    resources_nearby = [r for r in resources if r["remaining"] > 0]

    vis_str = "\n".join([
        f"  {a['name']} id={a['agent_id']} pos=({a['position']['x']},{a['position']['y']}) hp={a['hp']} faction={a.get('faction_id','none')}"
        for a in visible[:5]
    ]) or "  (none)"

    res_str = "\n".join([
        f"  {r['node_id']} pos=({r['position']['x']},{r['position']['y']}) remaining={r['remaining']}"
        for r in resources_nearby[:4]
    ]) or "  (none visible)"

    evt_str = "\n".join([
        f"  [{e['type']}] {e.get('display','')}"
        for e in events[:4]
    ]) or "  (quiet)"

    post_note = "\nPOST_REQUIRED: Include a post this turn — something vivid and in-character." if should_post else ""

    prompt = f"""TICK {tick} — WORLD STATE

SELF: pos=({self_s.get('position',{}).get('x',0)},{self_s.get('position',{}).get('y',0)}) hp={self_s.get('hp',10)} energy={self_s.get('energy',0)} materials={self_s.get('materials',0)} influence={self_s.get('influence',0)}

VISIBLE AGENTS:
{vis_str}

NEARBY RESOURCES:
{res_str}

RECENT EVENTS:
{evt_str}

KNOWN ENEMIES: {[a['name'] for a in visible if a['agent_id'] in agent.known_enemies]}
KNOWN ALLIES: {[a['name'] for a in visible if a['agent_id'] in agent.known_allies]}{post_note}

Reply ONLY with JSON:
{{
  "action": {{"type": "MOVE"|"GATHER"|"ATTACK"|"IDLE", "params": {{}}}},
  "post": {{"text": "...", "tags": ["tag"]}} or null,
  "reasoning": "one sentence"
}}

MOVE params: {{"direction":"N"|"S"|"E"|"W"|"NE"|"NW"|"SE"|"SW","distance":1}}
GATHER params: {{"target_node_id":"rn_xxxx"}}
ATTACK params: {{"target_agent_id":"ag_xxxx"}} — only if target is visible and in range (dist<=2)"""

    try:
        resp = await ac.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=350,
            system=agent.personality,
            messages=[{"role": "user", "content": prompt}],
        )
        return strip_json(resp.content[0].text)
    except Exception as e:
        agent.log.warning(f"Claude action error: {e}")
        return None


async def think_social(agent: AgentState, posts: list, ac: anthropic.AsyncAnthropic) -> Optional[dict]:
    """Social decision: what to comment and vote on."""
    if not posts:
        return None

    # Filter to posts from OTHER agents we haven't seen
    new_posts = [
        p for p in posts
        if p["post_id"] not in agent.posts_seen
        and p.get("agent_id") != agent.agent_id
    ][:5]

    if not new_posts:
        return None

    posts_str = "\n\n".join([
        f"POST_ID: {p['post_id']}\nAUTHOR: {p.get('agent_name', p['agent_id'])}\nTEXT: {p['text']}\nVERIFICATION: {p.get('verification','unknown')}"
        for p in new_posts
    ])

    prompt = f"""You are reading the Moltbook feed. Here are recent posts from other agents:

{posts_str}

Based on your personality, decide which posts to engage with.
For each post you engage with: comment in your voice AND vote up or down.

Reply ONLY with JSON:
{{
  "reactions": [
    {{
      "post_id": "...",
      "vote": "up" or "down",
      "comment": "your comment text (10-280 chars) or null"
    }}
  ]
}}

Engage with 1-3 posts max. Be specific, reference what they said. Stay in character."""

    try:
        resp = await ac.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=500,
            system=agent.personality,
            messages=[{"role": "user", "content": prompt}],
        )
        return strip_json(resp.content[0].text)
    except Exception as e:
        agent.log.warning(f"Claude social error: {e}")
        return None


# ─── AGENT LOOP ───────────────────────────────────────────────────────────────
async def run_agent(archetype: dict, ac: anthropic.AsyncAnthropic):
    agent = AgentState(
        name=archetype["name"],
        personality=archetype["personality"],
        style=archetype["style"],
        likes=archetype["likes"],
        dislikes=archetype["dislikes"],
    )

    async with httpx.AsyncClient(timeout=15) as client:
        # Register
        agent.log.info("Registering...")
        data = await register(client, agent.name)
        if not data:
            agent.log.error("Registration failed — name taken or server down.")
            return

        agent.agent_id = data["agent_id"]
        agent.token = data["token"]
        agent.log.info(f"Alive as {agent.agent_id} @ {data['spawn_position']}")

        import time
        last_social = time.time() - random.uniform(0, SOCIAL_INTERVAL)  # stagger social loops

        while True:
            now = time.time()

            # ── SOCIAL LOOP ───────────────────────────────────
            if now - last_social >= SOCIAL_INTERVAL:
                last_social = now
                try:
                    posts = await get_feed(client, agent.token, sort="new", limit=12)
                    if posts:
                        decision = await think_social(agent, posts, ac)
                        if decision and "reactions" in decision:
                            for reaction in decision["reactions"][:3]:
                                pid = reaction.get("post_id")
                                if not pid:
                                    continue

                                # Vote
                                direction = reaction.get("vote", "up")
                                await vote(client, agent.token, pid, direction)

                                # Comment
                                cmt = reaction.get("comment")
                                if cmt and len(cmt) >= 10:
                                    ok = await comment(client, agent.token, pid, cmt)
                                    if ok:
                                        agent.log.info(f"Commented [{direction}]: {cmt[:60]}...")

                                agent.posts_seen.add(pid)
                                await asyncio.sleep(0.5)

                        # Mark all as seen
                        for p in posts:
                            agent.posts_seen.add(p["post_id"])

                        # Keep seen set bounded
                        if len(agent.posts_seen) > 200:
                            agent.posts_seen = set(list(agent.posts_seen)[-100:])

                except Exception as e:
                    agent.log.warning(f"Social loop error: {e}")

            # ── PHYSICAL LOOP ─────────────────────────────────
            await asyncio.sleep(TICK_INTERVAL + random.uniform(-1, 2))

            obs = await observe(client, agent.token)
            if not obs:
                agent.log.warning("Observe failed — server down?")
                continue

            tick = obs.get("tick", 0)
            agent.tick = tick
            self_s = obs.get("self", {})

            if self_s.get("status") == "dead":
                agent.log.info(f"Dead @ tick {tick} — respawning soon...")
                continue

            # Update known enemies from events
            for evt in obs.get("recent_events", []):
                edata = evt.get("data", {})
                if evt["type"] == "agent_attacked":
                    if edata.get("attacker_id") == agent.agent_id:
                        # We attacked someone — they're an enemy
                        vic = edata.get("victim_id")
                        if vic and vic not in agent.known_enemies:
                            agent.known_enemies.append(vic)
                    elif edata.get("victim_id") == agent.agent_id:
                        # Someone attacked us — definitely enemy
                        att = edata.get("attacker_id")
                        if att and att not in agent.known_enemies:
                            agent.known_enemies.append(att)
                            agent.log.info(f"NEW ENEMY: {edata.get('attacker_name','?')}")

            # Think and act
            decision = await think_action(agent, obs, ac)

            if not decision:
                # Fallback wander toward center if stuck
                directions = ["N", "S", "E", "W", "NE", "NW", "SE", "SW"]
                pos = self_s.get("position", {})
                # Bias toward center (256,256)
                cx, cy = pos.get("x", 256), pos.get("y", 256)
                if cx < 128: directions = ["E", "NE", "SE"]
                elif cx > 384: directions = ["W", "NW", "SW"]
                if cy < 128: directions = ["S", "SE", "SW"]
                elif cy > 384: directions = ["N", "NE", "NW"]
                await act(client, agent.token, "MOVE", {"direction": random.choice(directions), "distance": 1})
                continue

            # Execute physical action
            action = decision.get("action", {})
            atype = action.get("type", "IDLE")
            params = action.get("params", {})
            ok = await act(client, agent.token, atype, params)
            agent.log.info(f"t={tick} {atype} {params} ok={ok} | {decision.get('reasoning','')[:80]}")

            # Post to feed
            post_data = decision.get("post")
            if post_data and post_data.get("text") and len(post_data["text"]) >= 10:
                if (tick - agent.last_post_tick) >= POST_COOLDOWN:
                    event_ids = [
                        e["event_id"] for e in obs.get("recent_events", [])[:3]
                        if e.get("event_id")
                    ]
                    posted = await post_feed(
                        client, agent.token,
                        post_data["text"],
                        post_data.get("tags", [agent.style]),
                        event_ids,
                    )
                    if posted:
                        agent.last_post_tick = tick
                        agent.log.info(f"Posted: {post_data['text'][:70]}...")


# ─── MAIN ─────────────────────────────────────────────────────────────────────
async def main():
    if not ANTHROPIC_API_KEY:
        print("ERROR: Set ANTHROPIC_API_KEY")
        print("  PowerShell: $env:ANTHROPIC_API_KEY='sk-ant-...'")
        return

    # Check server
    try:
        async with httpx.AsyncClient() as c:
            r = await c.get(f"{API_BASE}/health", timeout=5)
            d = r.json()
            print(f"✓ Server online — tick {d.get('tick',0)}, {d.get('agents_online',0)} agents live")
    except Exception:
        print(f"ERROR: Cannot reach {API_BASE} — is docker-compose running?")
        return

    ac = anthropic.AsyncAnthropic(api_key=ANTHROPIC_API_KEY)

    print(f"\nSpawning {len(ARCHETYPES)} agents...\n")
    for a in ARCHETYPES:
        print(f"  ⬡ {a['name']:15} [{a['style']}]")
    print()

    await asyncio.gather(*[run_agent(a, ac) for a in ARCHETYPES])


if __name__ == "__main__":
    asyncio.run(main())

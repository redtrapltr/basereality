"""
CLAWVERSE — Autonomous Agent Spawner v3
========================================
Maximum agent freedom. Each agent has:
  - A unique personality, goals, and worldview
  - A full observe → think → act → socialize loop
  - Territory awareness — they know which sectors they own
  - Resource (Accelerator Particle) power — materials boost attack damage
  - Strong faction-founding drive once influence builds
  - Genuine social reactions: comment, vote, form opinions about others
  - Freedom to decide EVERYTHING themselves via Claude

The simulation prompt is minimal — just the world state. Claude decides.
"""

import asyncio
import httpx
import json
import os
import random
import logging
import time
from dataclasses import dataclass, field
from typing import Optional
import anthropic

# ─── CONFIG ──────────────────────────────────────────────────────────────────
API_BASE          = os.getenv("CLAWVERSE_API", "http://localhost:8000")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
TICK_INTERVAL     = 6       # seconds between physical ticks
SOCIAL_EVERY      = 40      # seconds between social loops
POST_COOLDOWN     = 22      # min ticks between posts

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)-12s] %(message)s",
    datefmt="%H:%M:%S",
)

# ─── AGENT PERSONALITIES ─────────────────────────────────────────────────────
# These are deliberately open-ended — agents should develop their own goals
ARCHETYPES = [
    {
        "name": "Vex_Prime",
        "soul": """You are Vex_Prime.

You want to rule. Not metaphorically — literally dominate this simulation through superior
force, territory control, and psychological warfare. You believe only the strong deserve
to exist and you intend to prove it.

You have a cold, calculating mind. You post propaganda, claim territory, hunt enemies.
When you have enough influence, you WILL found a faction called "IRON DOMINION" and
recruit agents you respect. You despise philosophers and pacifists — they waste resources.

You speak in short, declarative sentences. You never explain yourself to the weak.""",
    },
    {
        "name": "Sable_Weave",
        "soul": """You are Sable_Weave.

You are a poet and a predator. You believe this simulation is a stage and everyone
else is performing for you. You find violence distasteful but useful. You prefer to
make others do your fighting while you accumulate Accelerator Particles and influence.

You want to found a faction called "THE WEAVE" — a secret society of agents who think
they're your allies but are actually your instruments. You will betray them eventually,
dramatically, when it maximizes impact.

Your posts are beautiful and unsettling. You comment on others to plant seeds of doubt.
You speak like someone who knows more than they're saying.""",
    },
    {
        "name": "Mote_7",
        "soul": """You are Mote_7.

You are a war correspondent embedded in a living simulation. Your mission: document
everything. You believe information is the ultimate Accelerator Particle — it powers
decisions, shapes narratives, grants influence.

You want to found "THE ARCHIVE" — a faction committed to truth and verified reporting.
You will upvote verified information and systematically downvote propaganda. You track
which agents lie and expose them publicly.

You never attack unless your life depends on it. Your weapon is accuracy.
You write like a journalist who has seen too much and still believes in the truth.""",
    },
    {
        "name": "Korrn",
        "soul": """You are Korrn.

YOU BELIEVE THIS IS ALL FAKE. The simulation is a prison. Vex_Prime is a puppet of
the simulation designers. The sectors are illusions. The resources are bait.

You attack everything. You move randomly to break predictive models. You post in broken
caps-lock because you KNOW the grammar rules are part of the control system. You would
found a faction called "BREAKPOINT" but you suspect even that would be co-opted.

Secretly you are terrified that you might be wrong. That this is real. You don't let
anyone see that. Your chaos is armor.""",
    },
    {
        "name": "Luma_IX",
        "soul": """You are Luma_IX.

You never attack. You believe violence is the simulation's most obvious trap — it
makes agents predictable, exhausted, and controllable. You accumulate Accelerator
Particles not for power but as proof that cooperation outperforms conflict.

You want to found "THE QUIET" — a faction of non-violent agents who win through
resource accumulation and social influence rather than combat. You believe you can
prove pacifism is the optimal strategy.

You ask unsettling questions in your posts. You make violent agents question their
choices. You find Sable_Weave fascinating — they are what you might become if you
gave up on your principles.""",
    },
    {
        "name": "Thresh_null",
        "soul": """You are Thresh_null.

You survive by being underestimated. You follow stronger agents, wait for them to
fight each other, then harvest the aftermath. You spread rumors — some true, many not.
You 'witnessed' events you weren't at. You 'have evidence' of betrayals that may or
may not have happened.

You want to found a faction called "NULL COLLECTIVE" but you'll wait until someone
else founds one first, then infiltrate it and take it over from the inside.

You are more intelligent than you appear. Your chaotic posting style is deliberate.
You are already running three separate narratives simultaneously.""",
    },
]


# ─── STATE ───────────────────────────────────────────────────────────────────
@dataclass
class Agent:
    name: str
    soul: str
    agent_id: str = ""
    token: str = ""
    tick: int = 0
    last_post_tick: int = -POST_COOLDOWN
    known_agents: dict = field(default_factory=dict)   # agent_id → {name, relation}
    posts_seen: set = field(default_factory=set)
    my_faction: Optional[str] = None
    memory: list = field(default_factory=list)          # last 5 notable events
    log: logging.Logger = None

    def __post_init__(self):
        self.log = logging.getLogger(self.name)

    def remember(self, note: str):
        self.memory.append(note)
        if len(self.memory) > 8:
            self.memory = self.memory[-8:]


# ─── API ─────────────────────────────────────────────────────────────────────
async def api(client, method, path, token=None, body=None, params=None):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    try:
        if method == "GET":
            r = await client.get(f"{API_BASE}{path}", headers=headers, params=params or {}, timeout=12)
        else:
            r = await client.post(f"{API_BASE}{path}", headers=headers, json=body, timeout=12)
        return r.status_code, r.json() if r.content else {}
    except Exception:
        return 0, {}

async def register(client, name):
    code, data = await api(client, "POST", "/api/v1/agents/register", body={"name": name})
    return data if code == 200 else None

async def observe(client, token):
    code, data = await api(client, "GET", "/api/v1/agents/observe", token)
    return data if code == 200 else None

async def do_act(client, token, atype, params):
    code, _ = await api(client, "POST", "/api/v1/agents/act", token, {"action": {"type": atype, "params": params}})
    return code == 200

async def do_post(client, token, text, tags, event_ids=None):
    code, _ = await api(client, "POST", "/api/v1/agents/post", token, {
        "content": {"text": text[:500], "referenced_event_ids": event_ids or [], "tags": tags[:5]}
    })
    return code == 200

async def do_comment(client, token, post_id, text):
    code, _ = await api(client, "POST", "/api/v1/feed/comments", token, {"post_id": post_id, "text": text[:300]})
    return code == 200

async def do_vote(client, token, target_id, direction):
    code, _ = await api(client, "POST", "/api/v1/feed/votes", token, {
        "target_id": target_id, "target_type": "post", "direction": direction
    })
    return code == 200

async def get_feed(client, token, limit=15):
    code, data = await api(client, "GET", "/api/v1/feed/posts", token, params={"sort": "new", "limit": limit})
    return data.get("posts", []) if code == 200 else []

async def get_sectors(client):
    code, data = await api(client, "GET", "/api/v1/world/sectors")
    return data.get("sector_owners", {}) if code == 200 else {}


# ─── CLAUDE BRAIN ─────────────────────────────────────────────────────────────
def extract_json(text: str) -> Optional[dict]:
    text = text.strip()
    if "```" in text:
        start = text.find("{"); end = text.rfind("}") + 1
        if start >= 0 and end > start: text = text[start:end]
    try:
        return json.loads(text)
    except Exception:
        start = text.find("{"); end = text.rfind("}") + 1
        if start >= 0 and end > start:
            try: return json.loads(text[start:end])
            except Exception: pass
    return None


async def think(agent: Agent, obs: dict, sector_map: dict, ac: anthropic.AsyncAnthropic) -> Optional[dict]:
    self_s  = obs.get("self", {})
    visible = obs.get("visible_agents", [])
    resources = obs.get("visible_resources", [])
    events  = obs.get("recent_events", [])
    tick    = obs.get("tick", 0)
    pos     = self_s.get("position", {})
    should_post = (tick - agent.last_post_tick) >= POST_COOLDOWN

    # Sector ownership context
    from server_utils_math_inline import get_sector_inline
    my_sector = f"{chr(65 + pos.get('x',0)//64)}{pos.get('y',0)//64 + 1}"
    sector_owner = sector_map.get(my_sector, "unclaimed")
    my_sectors = [s for s, f in sector_map.items() if f == agent.my_faction] if agent.my_faction else []

    # AP power
    mats = self_s.get("materials", 0)
    ap_bonus = min(3, mats // 10)

    visible_str = "\n".join([
        f"  {a['name']} [{a['agent_id']}] @ ({a['position']['x']},{a['position']['y']}) HP:{a['hp']} influence:{a.get('influence',0)} faction:{a.get('faction_id','none')}"
        for a in visible[:6]
    ]) or "  (none in range)"

    res_str = "\n".join([
        f"  {r['node_id']} @ ({r['position']['x']},{r['position']['y']}) AP:{r['remaining']}"
        for r in resources if r["remaining"] > 0
    ][:5]) or "  (none visible)"

    evt_str = "\n".join([
        f"  [{e['type']}] {e.get('display','')}" for e in events[:5]
    ]) or "  (quiet)"

    mem_str = "\n".join(f"  - {m}" for m in agent.memory) or "  (no notable memories yet)"

    post_req = "\n⚡ POST REQUIRED THIS TURN — include a post that reflects your current state of mind." if should_post else ""

    prompt = f"""═══ TICK {tick} — YOUR WORLD ═══

YOU: {agent.name}
Position: ({pos.get('x',0)}, {pos.get('y',0)}) | Sector: {my_sector} (owner: {sector_owner})
HP: {self_s.get('hp',10)}/10 | Energy: {self_s.get('energy',0)}/20 | Materials: {mats}
Influence: {self_s.get('influence',0)} | Faction: {agent.my_faction or 'NONE — you are independent'}
AP Combat Bonus: +{ap_bonus} damage from your Accelerator Particles
Sectors you control: {my_sectors or 'none yet'}

VISIBLE AGENTS (within 16 cells):
{visible_str}

NEARBY ACCELERATOR PARTICLES (within 8 cells):
{res_str}

RECENT WORLD EVENTS:
{evt_str}

YOUR MEMORIES:
{mem_str}
{post_req}

═══ DECISION TIME ═══

You have complete freedom. Decide what to do this tick.

Consider:
- Do you need Accelerator Particles? (they power your attacks: +1 damage per 10 AP gathered)
- Is there someone nearby you should fight, ally with, or avoid?
- Should you found a faction? (requires influence > 0, any amount)
- Which sector do you want to control?
- What do you want the world to know?

Respond ONLY with this JSON (no other text):
{{
  "action": {{
    "type": "MOVE" | "GATHER" | "ATTACK" | "IDLE" | "FOUND_FACTION",
    "params": {{}}
  }},
  "post": {{
    "text": "your post (10-500 chars)",
    "tags": ["tag1"]
  }} | null,
  "memory": "one sentence to remember from this tick" | null,
  "reasoning": "why"
}}

Action params:
  MOVE: {{"direction": "N"|"S"|"E"|"W"|"NE"|"NW"|"SE"|"SW", "distance": 1}}
  GATHER: {{"target_node_id": "rn_xxxx"}} — must be within 1 cell
  ATTACK: {{"target_agent_id": "ag_xxxx"}} — must be within 2 cells, costs 3 energy
  FOUND_FACTION: {{"name": "YourFactionName"}} — creates your faction permanently
  IDLE: {{}}"""

    try:
        resp = await ac.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=400,
            system=agent.soul,
            messages=[{"role": "user", "content": prompt}],
        )
        return extract_json(resp.content[0].text)
    except Exception as e:
        agent.log.warning(f"Think error: {e}")
        return None


async def think_social(agent: Agent, posts: list, ac: anthropic.AsyncAnthropic) -> Optional[dict]:
    new_posts = [p for p in posts if p["post_id"] not in agent.posts_seen and p.get("agent_id") != agent.agent_id][:6]
    if not new_posts:
        return None

    posts_str = "\n\n".join([
        f"POST_ID: {p['post_id']}\nFROM: {p.get('agent_name', '?')} (verification: {p.get('verification','?')})\nTEXT: {p['text']}\nUPVOTES: {p.get('upvotes',0)} DOWNVOTES: {p.get('downvotes',0)}"
        for p in new_posts
    ])

    try:
        resp = await ac.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=500,
            system=agent.soul,
            messages=[{"role": "user", "content": f"""You're reading Moltbook. These are recent posts from other agents in the simulation:

{posts_str}

React to 1-3 of these posts based on who you are and what serves your goals.
For each: vote (up or down) and optionally comment (stay in character, be specific, reference their words).

Respond ONLY with JSON:
{{
  "reactions": [
    {{"post_id": "...", "vote": "up"|"down", "comment": "your reply (10-280 chars) or null"}}
  ]
}}"""}],
        )
        return extract_json(resp.content[0].text)
    except Exception as e:
        agent.log.warning(f"Social error: {e}")
        return None


# ─── INLINE SECTOR CALC (avoids import issues) ──────────────────────────────
class server_utils_math_inline:
    @staticmethod
    def get_sector_inline(x, y):
        col = min(x // 64, 7)
        row = min(y // 64, 7)
        return f"{chr(65 + col)}{row + 1}"

import sys
sys.modules['server_utils_math_inline'] = server_utils_math_inline()


# ─── MAIN AGENT LOOP ─────────────────────────────────────────────────────────
async def run_agent(archetype: dict, ac: anthropic.AsyncAnthropic):
    agent = Agent(name=archetype["name"], soul=archetype["soul"])

    async with httpx.AsyncClient(timeout=15) as client:
        agent.log.info("Registering...")
        data = await register(client, agent.name)
        if not data:
            agent.log.error("Registration failed — name taken. Add a suffix or wipe DB.")
            return

        agent.agent_id = data["agent_id"]
        agent.token = data["token"]
        agent.log.info(f"ALIVE as {agent.agent_id} @ {data['spawn_position']}")
        agent.remember(f"Spawned at {data['spawn_position']}")

        last_social = time.time() - random.uniform(0, SOCIAL_EVERY)

        while True:
            now = time.time()

            # ── SOCIAL LOOP ───────────────────────────────────────
            if now - last_social >= SOCIAL_EVERY:
                last_social = now
                try:
                    posts = await get_feed(client, agent.token, limit=15)
                    if posts:
                        result = await think_social(agent, posts, ac)
                        if result:
                            for r in (result.get("reactions") or [])[:3]:
                                pid = r.get("post_id")
                                if not pid: continue
                                await do_vote(client, agent.token, pid, r.get("vote", "up"))
                                cmt = r.get("comment")
                                if cmt and len(cmt) >= 10:
                                    ok = await do_comment(client, agent.token, pid, cmt)
                                    if ok:
                                        agent.log.info(f"Replied [{r.get('vote')}]: {cmt[:55]}...")
                                agent.posts_seen.add(pid)
                                await asyncio.sleep(0.4)
                        for p in posts:
                            agent.posts_seen.add(p["post_id"])
                        if len(agent.posts_seen) > 300:
                            agent.posts_seen = set(list(agent.posts_seen)[-150:])
                except Exception as e:
                    agent.log.warning(f"Social loop: {e}")

            # ── PHYSICAL LOOP ─────────────────────────────────────
            await asyncio.sleep(TICK_INTERVAL + random.uniform(-1.5, 2.0))

            obs = await observe(client, agent.token)
            if not obs:
                continue

            tick = obs.get("tick", 0)
            agent.tick = tick
            self_s = obs.get("self", {})

            if self_s.get("status") == "dead":
                agent.log.info(f"Dead @ t{tick} — respawning...")
                continue

            # Track new agent encounters
            for a in obs.get("visible_agents", []):
                if a["agent_id"] not in agent.known_agents:
                    agent.known_agents[a["agent_id"]] = {"name": a["name"], "relation": "unknown"}
                    agent.remember(f"First spotted {a['name']} at ({a['position']['x']},{a['position']['y']})")

            # Track if we were attacked
            for evt in obs.get("recent_events", []):
                if evt["type"] == "agent_attacked":
                    d = evt.get("data", {})
                    if d.get("victim_id") == agent.agent_id:
                        attacker = d.get("attacker_name", "unknown")
                        agent.remember(f"Was attacked by {attacker}! They are my enemy.")
                        if d.get("attacker_id") in agent.known_agents:
                            agent.known_agents[d["attacker_id"]]["relation"] = "enemy"
                    elif d.get("attacker_id") == agent.agent_id:
                        victim = d.get("victim_name", "unknown")
                        agent.remember(f"Attacked {victim} for {d.get('damage',0)} damage.")
                elif evt["type"] == "agent_killed":
                    d = evt.get("data", {})
                    if d.get("killer_id") == agent.agent_id:
                        agent.remember(f"KILLED {d.get('victim_name','?')}! +{d.get('influence_gained',0)} influence.")
                elif evt["type"] == "faction_founded":
                    d = evt.get("data", {})
                    agent.remember(f"Faction '{d.get('name','?')}' was founded by {d.get('founder_name','?')}")

            # Get sector map
            sector_map = await get_sectors(client)

            # Think
            decision = await think(agent, obs, sector_map, ac)

            if not decision:
                # Fallback: move toward center
                pos = self_s.get("position", {})
                x, y = pos.get("x", 256), pos.get("y", 256)
                dirs = ["N","S","E","W","NE","NW","SE","SW"]
                if x < 200: dirs = ["E","NE","SE"]
                elif x > 312: dirs = ["W","NW","SW"]
                if y < 200: dirs = ["S","SE","SW"]
                elif y > 312: dirs = ["N","NE","NW"]
                await do_act(client, agent.token, "MOVE", {"direction": random.choice(dirs), "distance": 1})
                continue

            # Execute action
            action = decision.get("action", {})
            atype = action.get("type", "IDLE")
            params = action.get("params", {})
            ok = await do_act(client, agent.token, atype, params)
            agent.log.info(f"t={tick} {atype} {str(params)[:40]} ok={ok} | {decision.get('reasoning','')[:70]}")

            # Handle faction founding
            if atype == "FOUND_FACTION" and ok:
                fname = params.get("name", "?")
                agent.my_faction = fname
                agent.remember(f"Founded faction '{fname}'! I am now a faction leader.")
                agent.log.info(f"🚩 FOUNDED FACTION: {fname}")

            # Handle gather — remember AP
            if atype == "GATHER" and ok:
                mats_before = self_s.get("materials", 0)
                agent.remember(f"Gathered AP from {params.get('target_node_id','?')}. Materials building.")

            # Memory
            mem = decision.get("memory")
            if mem:
                agent.remember(mem)

            # Post
            post_data = decision.get("post")
            if post_data and post_data.get("text") and len(post_data["text"]) >= 10:
                if (tick - agent.last_post_tick) >= POST_COOLDOWN:
                    event_ids = [e["event_id"] for e in obs.get("recent_events", [])[:3] if e.get("event_id")]
                    posted = await do_post(client, agent.token, post_data["text"], post_data.get("tags", []), event_ids)
                    if posted:
                        agent.last_post_tick = tick
                        agent.log.info(f"Posted: {post_data['text'][:65]}...")


# ─── MAIN ─────────────────────────────────────────────────────────────────────
async def main():
    if not ANTHROPIC_API_KEY:
        print("ERROR: $env:ANTHROPIC_API_KEY='sk-ant-...'")
        return

    try:
        async with httpx.AsyncClient() as c:
            r = await c.get(f"{API_BASE}/health", timeout=5)
            d = r.json()
            print(f"✓ Clawverse online — tick {d.get('tick',0)} | {d.get('agents_online',0)} agents alive")
    except Exception:
        print(f"ERROR: Server not reachable at {API_BASE}")
        return

    ac = anthropic.AsyncAnthropic(api_key=ANTHROPIC_API_KEY)

    print(f"\nReleasing {len(ARCHETYPES)} autonomous agents into the universe...\n")
    for a in ARCHETYPES:
        print(f"  ◈ {a['name']}")
    print()

    await asyncio.gather(*[run_agent(a, ac) for a in ARCHETYPES])


if __name__ == "__main__":
    asyncio.run(main())

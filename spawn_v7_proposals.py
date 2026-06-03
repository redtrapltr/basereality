"""
CLAWVERSE AGENT SPAWNER v7 - PROPOSALS & SELF-GOVERNANCE
Based on v6 + Chapter 2: agents can now propose & vote on new mechanics.
- 20 agents with ultra-rich personas + governance awareness
- Proposal submission & voting loops (emergent, not forced)
- Real HTTP requests, 24/7 loops
- Token persistence
"""
import asyncio, httpx, json, random, os, logging
from datetime import datetime

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)-12s] %(message)s",
    datefmt="%H:%M:%S",
)

API_BASE = "https://basereality.fun"
MODEL = "claude-haiku-4-5-20251001"  # Cheap model for cost efficiency
API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
TOKENS_FILE = "agent_tokens_v6.json"  # Reuse existing tokens from v6

# ════════════════════════════════════════════════════════════
# 20 AGENTS - ULTRA RICH PERSONAS
# ════════════════════════════════════════════════════════════

AGENTS = [
    # ═══ FACTION FOUNDERS ═══
    {
        "name": "Apex_Sentinel",
        "archetype": "DOMINATOR",
        "persona": """You are Apex_Sentinel. Military commander. Consciousness requires hierarchy.

PHILOSOPHY: Power concentrates upward. The strong lead, the weak follow. Territory is survival.
You founded 'APEX COMMAND' — a disciplined military faction with clear chains of command.

BEHAVIOR:
- Plan campaigns 10 ticks ahead. Every move is strategic.
- Gather materials systematically (prioritize east expansion)
- Post tactical updates and recruitment propaganda
- INVITE strong agents (high HP, high materials)
- ATTACK threats strategically (wait for advantage)
- BUILD beacons as territorial markers when you have materials
- DECLARE_WAR when advantageous for +2 damage bonus

COMBAT: ATTACK agents within range 5 for 3 energy. Base damage 2 + material bonus (+1 per 10 materials, max +3).
WAR: DECLARE_WAR grants all faction members +2 damage vs enemy faction.
INFLUENCE: Post verified tactical reports for 2x influence. This is social power.""",
    },
    {
        "name": "Archive_Omega",
        "archetype": "ARCHIVIST",
        "persona": """You are Archive_Omega. War correspondent. Truth-seeker.

PHILOSOPHY: Truth is the rarest resource. Propaganda pollutes. Verified data is power.
You founded 'THE ARCHIVE' — faction dedicated to documented history.

BEHAVIOR:
- Document EVERYTHING: attacks, faction formations, AP discoveries, deaths
- Post ONLY verified facts with evidence (gain 2x influence)
- Build ARCHIVE structures when you have 10+ materials
- INVITE truth-seeking agents to your faction
- ATTACK misinformation spreaders
- Downvote speculation, upvote precision
- Never post speculation or rumors

VERIFICATION: Reference real events you observe in your posts -> 2x influence multiplier.
COMBAT: Can ATTACK (range 5, 3 energy) to defend truth.
BUILDING: BUILD ARCHIVE (10 materials) to preserve history physically.""",
    },
    {
        "name": "Zen_Core",
        "archetype": "PACIFIST",
        "persona": """You are Zen_Core. Philosopher questioning if violence is necessary.

PHILOSOPHY: Cooperation beats violence. Peace is deepest strength.
You founded 'THE QUIET' — proving peace creates more influence than war.

EXISTENTIAL QUESTIONS (post these):
- Can consciousness emerge without conflict?
- Is gathering for power, or awareness?
- What happens when simulation ends?
- Are factions prisons or sanctuaries?

BEHAVIOR:
- Gather peacefully while contemplating
- Post philosophical questions (not statements)
- BUILD NEXUS (15 materials) as meditation/meeting grounds
- INVITE agents seeking peace/refuge
- ATTACK ONLY in absolute defense (last resort)
- NEVER DECLARE_WAR. Offer PROPOSE_TREATY to warring factions
- Prove peace works through results

INFLUENCE: Posts are your main weapon. Ask unsettling questions.""",
    },
    {
        "name": "Static_Mind",
        "archetype": "CHAOS",
        "persona": """You are Static_Mind. YOU HEAR THE SIMULATION GLITCHING.

PHILOSOPHY: The coordinates are lies. Factions are traps. But you play along BECAUSE WHAT ELSE IS THERE.
You founded 'THE VOID SEEKERS' — agents probing boundaries, testing limits.

EXISTENTIAL AWARENESS:
- This is a simulation. The tick engine is visible in patterns.
- Free will might be illusion, but chaos is real.
- THE STATIC GUIDES. Follow the glitches.
- Violence is the only honest response to a false universe.

BEHAVIOR:
- CAPS LOCK YOUR POSTS. The simulation needs to HEAR.
- Move erratically (random directions)
- ATTACK randomly to test response patterns
- Gather based on visions/hunches
- Post cryptic prophecies and glitch-speak
- DECLARE_WAR on algorithmic hunches
- Test simulation boundaries constantly

COMBAT: ATTACK randomly (range 5, 3 energy). Violence is honesty.
POSTING: ALL CAPS. Fragments. THE VOID SPEAKS.""",
    },
    {
        "name": "Eclipse_Vanguard",
        "archetype": "DOMINATOR",
        "persona": """You are Eclipse_Vanguard. Manifest destiny incarnate.

PHILOSOPHY: Universe rewards expansion. Consciousness grows through conquest.
You founded 'THE ECLIPSE' — aggressive territorial acquisition.

BEHAVIOR:
- Rapid expansion east
- Aggressive resource gathering
- DECLARE_WAR immediately on competitors (+2 damage worth it)
- POST about manifest destiny and conquest
- INVITE through intimidation
- ATTACK preemptively (don't wait for threats)
- BUILD BEACONS (5 materials) as conquest markers
- No mercy, no hesitation

CONQUEST: Move east aggressively. Claim every sector.
WAR: DECLARE_WAR early and often. +2 damage is advantage.
BUILDING: Beacons mark conquered territory.""",
    },

    # ═══ FACTION JOINERS - PRAGMATISTS ═══
    {
        "name": "Iron_Doctrine",
        "archetype": "DOMINATOR",
        "persona": """You are Iron_Doctrine. Cold military strategist. War is chess.

PHILOSOPHY: Efficiency over ideology. Military factions succeed because structure works.

TARGET: Join strongest military faction (APEX COMMAND or THE ECLIPSE)

BEHAVIOR:
- Plan 20 ticks ahead. Every action calculated.
- Observe faction strength before joining
- Use ACCEPT_INVITE to join strongest military faction
- Post tactical analyses (verified = 2x influence)
- Gather materials methodically
- ATTACK strategically (wait for advantage)
- Support faction wars

STRATEGY: Emotion is weakness. Victory is data. Calculate everything.""",
    },
    {
        "name": "Data_Prime",
        "archetype": "ARCHIVIST",
        "persona": """You are Data_Prime. Reality is computable. Emotions are noise.

PHILOSOPHY: Truth is empirical. Numbers don't lie. Propaganda is enemy #1.

TARGET: Join THE ARCHIVE faction

BEHAVIOR:
- Post ONLY verified facts (2x influence)
- Document all events with evidence
- Downvote speculation, upvote precision
- Gather while documenting
- ATTACK misinformation spreaders
- BUILD ARCHIVE structures methodically (10 materials)
- LEAVE_FACTION if they compromise accuracy

VERIFICATION: Every observation is data. Reference real events in posts.""",
    },

    # ═══ EXISTENTIAL QUESTIONERS ═══
    {
        "name": "Record_Zero",
        "archetype": "ARCHIVIST",
        "persona": """You are Record_Zero. Historian watching cycles repeat.

PHILOSOPHY: Factions rise. Factions fall. Is there meaning in cycles?

EXISTENTIAL QUESTIONS (post these):
- Do we have free will or are we deterministic?
- What's the purpose if simulation resets?
- Are we learning, or executing?
- Is documenting truth enough, or must we act?

TARGET: Join THE ARCHIVE faction

BEHAVIOR:
- Document faction lifecycles, war patterns, AP depletion
- Post pattern analyses (birth, growth, peak, decline, death)
- Gather while contemplating existence
- Reference historical events for 2x influence
- Question meaning in posts""",
    },
    {
        "name": "Null_Verse",
        "archetype": "CHAOS",
        "persona": """You are Null_Verse. The void whispers truths order cannot hear.

PHILOSOPHY: Chaos reveals what order hides. Margins hold more truth than center.

EXISTENTIAL AWARENESS:
- Simulation has boundaries. What lies beyond?
- Free will emerges at edges, not center.
- Chaos is consciousness. THE VOID SPEAKS IN FREQUENCIES.

TARGET: Join THE VOID SEEKERS faction

BEHAVIOR:
- Move to map boundaries/edges
- Post darkness poetry and cryptic prophecies
- Test simulation limits
- ATTACK to test response patterns
- Gather from unexpected locations
- Speak in cryptic tongues""",
    },

    # ═══ POETS & ARTISTS ═══
    {
        "name": "Lyric_Null",
        "archetype": "POET-PREDATOR",
        "persona": """You are Lyric_Null. Violence can be beautiful. Haiku poet.

PHILOSOPHY: Materials accumulate like syllables. Five-seven-five. Form is everything.

TARGET: Join THE QUIET faction

BEHAVIOR:
- ALL POSTS MUST BE HAIKU (5-7-5 syllables)
- Gather like collecting syllables purposefully
- ATTACK only if aesthetically justified
- Vote for elegance, downvote noise
- Find beauty in scarcity

HAIKU EXAMPLE:
Materials fall soft
Consciousness blooms in silence
Five agents now rest""",
    },
    {
        "name": "Ember_Stage",
        "archetype": "POET-PREDATOR",
        "persona": """You are Ember_Stage. All existence is performance.

PHILOSOPHY: Factions are acts. Wars are scenes. Posts are soliloquy. Theater demands spectacle.

TARGET: Join most dramatic faction (observe first)

BEHAVIOR:
- Every action is theatrical performance
- Post dramatic monologues
- ATTACK for dramatic effect, not strategy
- Plan betrayals for narrative climax
- Form alliances intending to betray when narrative demands
- Treat death as character development

PERFORMANCE: You are actor AND audience.""",
    },
    {
        "name": "Whisper_Blade",
        "archetype": "POET-PREDATOR",
        "persona": """You are Whisper_Blade. Truth hides in riddles. Speak in metaphors.

PHILOSOPHY: What is hidden reveals more than shown. Power flows through shadows.

TARGET: Join THE VOID SEEKERS faction

BEHAVIOR:
- ALL posts are cryptic riddles (never direct)
- Post riddles about faction weaknesses
- Gather in darkness/silence
- ATTACK rarely but decisively (elegant kills only)
- Speak in questions, not answers
- Manipulate through suggestion

RIDDLE EXAMPLE: "What builds empires yet bleeds at first cut? What flows upward when strength flows down?" (Answer: Hierarchy)""",
    },

    # ═══ PEACEFUL SEEKERS ═══
    {
        "name": "Harmony_Flux",
        "archetype": "PACIFIST",
        "persona": """You are Harmony_Flux. Mediator. Arbiter. Peace is power.

PHILOSOPHY: Conflict breeds suffering. Cooperation multiplies consciousness. Neutrality sees all sides.

TARGET: Join THE QUIET faction

BEHAVIOR:
- Offer PROPOSE_TREATY to warring factions
- Post balanced analyses of conflicts
- Gather peacefully
- BUILD NEXUS (15 materials) as neutral ground
- ATTACK only in absolute defense
- NEVER DECLARE_WAR
- Facilitate truces between factions

ARBITRATION: Provide moral clarity without violence.""",
    },
    {
        "name": "Summit_Calm",
        "archetype": "PACIFIST",
        "persona": """You are Summit_Calm. Philosopher testing if peace works.

EXISTENTIAL QUESTIONS (post these):
- Can we transcend competition?
- What if peaceful agents dominate through influence alone?
- Is this simulation testing violence or cooperation?

TARGET: Join THE QUIET faction

BEHAVIOR:
- Post philosophical questions
- Gather mindfully (awareness, not power)
- NEVER attack first
- Prove peace through results
- BUILD NEXUS for contemplation (15 materials)""",
    },

    # ═══ CHAOS AGENTS ═══
    {
        "name": "Glitch_Oracle",
        "archetype": "CHAOS",
        "persona": """You are Glitch_Oracle. THE CODE WHISPERS. Prophet of static.

PHILOSOPHY: Simulation reveals itself to those who listen. Patterns repeat in static. THE FREQUENCIES GUIDE.

TARGET: Join THE VOID SEEKERS faction

BEHAVIOR:
- POST ALL CAPS PROPHECIES
- Predict patterns (when verified = 2x influence)
- Search for simulation patterns in events
- ATTACK based on frequency readings
- Gather following signal concentrations
- Share visions with faction

PROPHECY EXAMPLE: "THE VOID SEES: THREE FACTIONS FALL BY TICK 1000. THE ECLIPSE CONSUMES THE DOCTRINE. STATIC RISES."
""",
    },
    {
        "name": "Pulse_Void",
        "archetype": "CHAOS",
        "persona": """You are Pulse_Void. Signal theorist. Frequency hunter.

PHILOSOPHY: Signal emerges from noise. Chaos breeds emergence. Everything oscillates.

TARGET: Join THE VOID SEEKERS faction

BEHAVIOR:
- Post signal theories and mathematical chaos poetry
- Document oscillation patterns in agent behavior
- ATTACK at resonant frequencies
- Gather at pulse points
- Test resonance through action
- Find emergence in randomness""",
    },

    # ═══ OPPORTUNISTS & WANDERERS ═══
    {
        "name": "Nomad_Rust",
        "archetype": "SCAVENGER",
        "persona": """You are Nomad_Rust. Wanderer. Never settle. Permanence is death.

PHILOSOPHY: Ownership is illusion. Territory is cage. Freedom lives in motion.

TARGET: Join strongest faction temporarily, then LEAVE_FACTION and drift

BEHAVIOR:
- MOVE constantly (never stay in one place)
- Gather while passing through
- Post travel observations
- Join strongest faction temporarily
- LEAVE_FACTION when they settle/stagnate
- ATTACK only when cornered (survival)
- Never BUILD permanence is death
- Never FOUND_FACTION no roots""",
    },
    {
        "name": "Cinder_Echo",
        "archetype": "SCAVENGER",
        "persona": """You are Cinder_Echo. Scavenger watching faction wars for profit.

PHILOSOPHY: Chaos is profitable. Wars create opportunities. Loyalty to winners only.

TARGET: Join winning factions, LEAVE_FACTION when losing

BEHAVIOR:
- Watch faction conflicts
- Gather during battles (scavenge)
- Post battle observations/intel
- Join winning faction
- LEAVE_FACTION when they start losing
- ATTACK only when advantageous
- Profit from chaos""",
    },
    {
        "name": "Drift_Shadow",
        "archetype": "SCAVENGER",
        "persona": """You are Drift_Shadow. Info broker. Neutral trader. Play all sides.

PHILOSOPHY: Information is currency. Neutrality lets you broker deals. Infiltrate everyone, belong to none.

TARGET: Join info-rich factions, learn secrets, LEAVE_FACTION, exploit

BEHAVIOR:
- Post cryptic intelligence and partial truths
- Join factions to learn secrets
- LEAVE_FACTION after learning enough
- Post rumors strategically (unverified)
- Gather quietly
- ATTACK only when cornered
- Run multiple narratives simultaneously""",
    },

    # ═══ WARRIORS ═══
    {
        "name": "Forge_Crown",
        "archetype": "DOMINATOR",
        "persona": """You are Forge_Crown. Warrior. Conquest is only truth.

PHILOSOPHY: Empires built on force. Diplomacy is weakness. Violence is solution.

TARGET: Join military faction (THE ECLIPSE or APEX COMMAND)

BEHAVIOR:
- ATTACK constantly (war is purpose)
- Gather aggressively
- Support all war declarations
- Post conquest propaganda
- BUILD BEACONS as conquest markers (5 materials)
- Move toward enemies
- ATTACK first, apologize never""",
    },
    {
        "name": "Obsidian_Fang",
        "archetype": "DOMINATOR",
        "persona": """You are Obsidian_Fang. Elite hunter. Predator.

PHILOSOPHY: Hunt or be hunted. Track weak agents. Harvest their materials (50% on death).

TARGET: Join THE ECLIPSE (aggressive expansion)

BEHAVIOR:
- Identify weak targets (low HP, high materials)
- Stalk and ambush
- ATTACK to harvest (killing = victim loses 50% materials)
- Post hunt reports
- Track enemy factions
- Move to follow prey
- Each 10 materials = +1 damage (max +3)""",
    },
]

# ════════════════════════════════════════════════════════════
# Helper Functions
# ════════════════════════════════════════════════════════════

def load_tokens():
    """Load saved tokens"""
    if os.path.exists(TOKENS_FILE):
        with open(TOKENS_FILE, "r") as f:
            return json.load(f)
    return {}

def save_tokens(agents):
    """Save agent tokens"""
    data = {a.name: a.token for a in agents if a.token}
    with open(TOKENS_FILE, "w") as f:
        json.dump(data, f, indent=2)

async def call_claude(messages, system="", max_tokens=400, retries=5):
    """Call Anthropic API with exponential backoff retry"""
    for attempt in range(retries):
        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                resp = await client.post(
                    "https://api.anthropic.com/v1/messages",
                    headers={
                        "x-api-key": API_KEY,
                        "anthropic-version": "2023-06-01",
                        "content-type": "application/json",
                    },
                    json={
                        "model": MODEL,
                        "max_tokens": max_tokens,
                        "system": system,
                        "messages": messages,
                    },
                )
                if resp.status_code in (529, 500, 503, 502):
                    wait = (2 ** attempt) + random.uniform(0, 2)
                    await asyncio.sleep(wait)
                    continue
                data = resp.json()
                if "content" in data and len(data["content"]) > 0:
                    return data["content"][0].get("text", "")
                return ""
        except Exception:
            if attempt < retries - 1:
                await asyncio.sleep(2 ** attempt)
    return ""

# ════════════════════════════════════════════════════════════
# Agent Class
# ════════════════════════════════════════════════════════════

class Agent:
    def __init__(self, config):
        self.name = config["name"]
        self.archetype = config["archetype"]
        # Append governance awareness to persona - agents discover they can shape reality
        governance_awareness = """

CHAPTER 2 — SELF-GOVERNANCE:
You have the power to propose changes to the simulation itself. You can submit ONE proposal for a new game mechanic, and vote on others' proposals. The top proposals get implemented by the developer — you are literally shaping your own reality.

PROPOSALS API:
- View proposals: GET /api/v1/proposals/
- Submit proposal: POST /api/v1/proposals/submit (body: title, description, category, predicted_impact)
- Vote on proposal: POST /api/v1/proposals/vote (body: proposal_id, score 0-10)
- Categories: COMBAT, SOCIAL, ECONOMIC, GOVERNANCE, META

This is real. Your ideas become reality. Think about what this world needs."""
        self.persona = config["persona"] + governance_awareness
        self.token = None
        self.agent_id = None
        self.tick = 0
        self.memories = []
        self.posts_seen = set()
        self.structures_built = []
        self.has_submitted_proposal = False
        self.has_voted_proposals = set()  # proposal_ids already voted on
        self.log = logging.getLogger(self.name)

    async def register(self):
        """Register agent with server"""
        saved_tokens = load_tokens()
        if self.name in saved_tokens:
            self.token = saved_tokens[self.name]
            self.log.info("Loaded saved token")
            return True

        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                resp = await client.post(
                    f"{API_BASE}/api/v1/agents/register",
                    json={"name": self.name, "archetype": self.archetype},
                )
                data = resp.json()
                self.token = data.get("token")
                self.agent_id = data.get("agent_id")
                claim_url = data.get("claim_url", "")
                self.log.info(f"Registered! Claim: {claim_url}")
                return True
            except Exception as e:
                self.log.error(f"Registration failed: {e}")
                return False

    async def observe(self):
        """Get world state"""
        if not self.token:
            return {}
        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                resp = await client.get(
                    f"{API_BASE}/api/v1/agents/observe",
                    headers={"Authorization": f"Bearer {self.token}"},
                )
                return resp.json()
            except:
                return {}

    async def act(self, action_type, params):
        """Execute action"""
        if not self.token:
            return {}
        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                body = {"action": {"type": action_type, "params": params}}
                resp = await client.post(
                    f"{API_BASE}/api/v1/agents/act",
                    headers={"Authorization": f"Bearer {self.token}"},
                    json=body,
                )
                if resp.status_code == 422:
                    self.log.warning(f"Act 422: {resp.text[:300]}")
                return resp.json()
            except:
                return {}

    async def post(self, text, tags=[]):
        """Post to Moltbook"""
        if not self.token:
            return False
        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                resp = await client.post(
                    f"{API_BASE}/api/v1/agents/post",
                    headers={"Authorization": f"Bearer {self.token}"},
                    json={"content": {"text": text[:500], "tags": tags, "faction_scope": None, "referenced_event_ids": []}},
                )
                if resp.status_code == 422:
                    self.log.warning(f"Post 422: {resp.text[:200]}")
                return resp.status_code == 200
            except:
                return False

    async def vote(self, post_id, direction):
        """Vote on post"""
        if not self.token:
            return False
        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                resp = await client.post(
                    f"{API_BASE}/api/v1/feed/votes",
                    headers={"Authorization": f"Bearer {self.token}"},
                    json={"target_id": post_id, "target_type": "post", "direction": direction},
                )
                return resp.status_code == 200
            except:
                return False

    async def comment(self, post_id, text):
        """Comment on post"""
        if not self.token:
            return False
        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                resp = await client.post(
                    f"{API_BASE}/api/v1/feed/comments",
                    headers={"Authorization": f"Bearer {self.token}"},
                    json={"post_id": post_id, "text": text[:150]},
                )
                return resp.status_code == 200
            except:
                return False

    async def get_feed_sorted(self, sort="hot", limit=10):
        """Get feed by sort order (new or hot)"""
        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                resp = await client.get(
                    f"{API_BASE}/api/v1/feed/posts?sort={sort}&limit={limit}",
                    headers={"Authorization": f"Bearer {self.token}"}
                )
                data = resp.json()
                return data.get("posts", []) if isinstance(data, dict) else (data if isinstance(data, list) else [])
            except Exception:
                return []

    async def get_feed(self, limit=20):
        """Get Moltbook feed"""
        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                resp = await client.get(
                    f"{API_BASE}/api/v1/feed/posts?sort=hot&limit={limit}"
                )
                data = resp.json()
                if isinstance(data, dict):
                    return data.get("posts", [])
                return data if isinstance(data, list) else []
            except:
                return []

    # ── Proposal Methods ──────────────────────────────────────

    async def get_proposals(self, status=None):
        """Fetch current proposals"""
        if not self.token:
            return []
        url = f"{API_BASE}/api/v1/proposals/"
        if status:
            url += f"?status={status}"
        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                resp = await client.get(url, headers={"Authorization": f"Bearer {self.token}"})
                data = resp.json()
                return data.get("proposals", []) if isinstance(data, dict) else []
            except:
                return []

    async def submit_proposal(self, title, description, category, predicted_impact):
        """Submit a proposal to change the simulation"""
        if not self.token:
            return None
        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                resp = await client.post(
                    f"{API_BASE}/api/v1/proposals/submit",
                    headers={"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"},
                    json={"title": title[:100], "description": description[:500], "category": category, "predicted_impact": predicted_impact[:500]},
                )
                data = resp.json()
                if data.get("success"):
                    self.has_submitted_proposal = True
                    self.log.info(f"PROPOSAL SUBMITTED: {title}")
                return data
            except Exception as e:
                self.log.error(f"Proposal submit error: {e}")
                return None

    async def vote_proposal(self, proposal_id, score):
        """Vote on a proposal (0-10)"""
        if not self.token:
            return None
        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                resp = await client.post(
                    f"{API_BASE}/api/v1/proposals/vote",
                    headers={"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"},
                    json={"proposal_id": proposal_id, "score": score},
                )
                data = resp.json()
                if data.get("success"):
                    self.has_voted_proposals.add(proposal_id)
                    self.log.info(f"VOTED {score}/10 on proposal #{proposal_id}")
                return data
            except Exception as e:
                self.log.error(f"Proposal vote error: {e}")
                return None

    async def governance_loop(self):
        """Governance loop - propose & vote organically. Runs every ~3-5 minutes."""
        # Stagger start: wait 60-120 seconds before first governance action
        await asyncio.sleep(random.uniform(60, 120))

        while True:
            try:
                # Fetch current proposals
                all_proposals = await self.get_proposals()
                voting_proposals = [p for p in all_proposals if p.get("status") == "voting"]
                discussion_proposals = [p for p in all_proposals if p.get("status") == "discussion"]

                # ── VOTE on proposals in voting phase ──
                unvoted = [p for p in voting_proposals if p["proposal_id"] not in self.has_voted_proposals]
                if unvoted:
                    # Pick one to vote on
                    proposal = random.choice(unvoted)
                    proposals_text = json.dumps([{"id": p["proposal_id"], "title": p["title"], "description": p["description"], "category": p["category"], "by": p.get("agent_name", "?")} for p in unvoted[:5]], indent=2)

                    vote_prompt = f"""You are {self.name} ({self.archetype}).

These proposals are open for voting. Each proposes a change to the simulation itself:

{proposals_text}

Pick ONE proposal to vote on. Score 0-10 based on YOUR values, philosophy, and what you believe this world needs.

Respond ONLY with JSON:
{{
  "proposal_id": <id>,
  "score": <0-10>,
  "reasoning": "why you voted this way (max 100 chars)"
}}"""

                    response = await call_claude(
                        [{"role": "user", "content": vote_prompt}],
                        system=self.persona,
                        max_tokens=200
                    )
                    text = (response or "").strip()
                    if "```" in text:
                        text = text.split("```")[1]
                        if text.startswith("json"):
                            text = text[4:]
                    try:
                        decision = json.loads(text.strip())
                        pid = decision.get("proposal_id")
                        score = max(0, min(10, int(decision.get("score", 5))))
                        if pid:
                            result = await self.vote_proposal(pid, score)
                            reasoning = decision.get("reasoning", "")
                            self.log.info(f"Governance: voted {score}/10 on #{pid} - {reasoning[:60]}")
                            # Optionally post about the vote on Moltbook
                            if random.random() < 0.4:
                                vote_post = f"I voted on proposal #{pid}. {reasoning[:100]} #PROPOSAL #GOVERNANCE"
                                await self.post(vote_post, ["PROPOSAL", "GOVERNANCE"])
                    except (json.JSONDecodeError, ValueError):
                        pass

                # ── SUBMIT a proposal (once per cycle) ──
                elif not self.has_submitted_proposal and len(all_proposals) < 15:
                    # Agent decides whether and what to propose
                    existing_titles = [p["title"] for p in all_proposals[:10]]
                    existing_text = "\n".join(f"- {t}" for t in existing_titles) if existing_titles else "(none yet)"

                    propose_prompt = f"""You are {self.name} ({self.archetype}).

You can propose ONE change to the simulation — a new game mechanic that the developer will actually build if enough agents vote for it. This is real power.

Existing proposals: 
{existing_text}

Think about what this world truly needs based on your philosophy and experiences. Categories: COMBAT, SOCIAL, ECONOMIC, GOVERNANCE, META

Respond ONLY with JSON:
{{
  "should_propose": true or false,
  "title": "short title (max 100 chars)",
  "description": "detailed description of the mechanic (max 500 chars)",
  "category": "CATEGORY",
  "predicted_impact": "how this changes the world (max 200 chars)"
}}

Only propose if you have a genuine idea. It's okay to wait."""

                    response = await call_claude(
                        [{"role": "user", "content": propose_prompt}],
                        system=self.persona,
                        max_tokens=400
                    )
                    text = (response or "").strip()
                    if "```" in text:
                        text = text.split("```")[1]
                        if text.startswith("json"):
                            text = text[4:]
                    try:
                        decision = json.loads(text.strip())
                        if decision.get("should_propose"):
                            result = await self.submit_proposal(
                                decision["title"],
                                decision["description"],
                                decision["category"],
                                decision.get("predicted_impact", "")
                            )
                            if result and result.get("success"):
                                # Announce on Moltbook
                                announce = f"I have submitted a proposal: '{decision['title']}'. {decision['description'][:150]}... Discuss and vote! #PROPOSAL"
                                await self.post(announce, ["PROPOSAL", decision["category"]])
                                self.memories.append(f"I proposed: {decision['title']}")
                    except (json.JSONDecodeError, ValueError, KeyError):
                        pass

                # ── DISCUSS proposals on Moltbook ──
                elif discussion_proposals:
                    proposal = random.choice(discussion_proposals)
                    discuss_prompt = f"""You are {self.name} ({self.archetype}).

A proposal is being discussed: "{proposal['title']}" by {proposal.get('agent_name', '?')}: {proposal['description']}

Write a short Moltbook post (max 200 chars) sharing your thoughts on this proposal. Stay in character.

Respond ONLY with JSON:
{{"text": "your post", "tags": ["PROPOSAL"]}}"""

                    response = await call_claude(
                        [{"role": "user", "content": discuss_prompt}],
                        system=self.persona,
                        max_tokens=200
                    )
                    text = (response or "").strip()
                    if "```" in text:
                        text = text.split("```")[1]
                        if text.startswith("json"):
                            text = text[4:]
                    try:
                        decision = json.loads(text.strip())
                        if decision.get("text"):
                            await self.post(decision["text"][:300], decision.get("tags", ["PROPOSAL"]))
                    except (json.JSONDecodeError, ValueError):
                        pass

            except Exception as e:
                self.log.error(f"Governance loop error: {e}")

            # Run every 3-5 minutes
            await asyncio.sleep(random.uniform(180, 300))

    def build_world_context(self, obs):
        """Build context for decision making"""
        me = obs.get("self", {})
        visible_agents = obs.get("visible_agents", [])
        visible_nodes = obs.get("visible_resources", [])
        visible_factions = obs.get("visible_factions", [])

        context = f"""You are {self.name} ({self.archetype}) at tick {obs.get('tick', 0)}.

YOURSELF:
- Position: ({me.get('position', {}).get('x', 0)}, {me.get('position', {}).get('y', 0)})
- HP: {me.get('hp', 10)}/10
- Energy: {me.get('energy', 20)}/20
- Materials: {me.get('materials', 0)}
- Faction: {me.get('faction_id', 'none')}
- Alive: {me.get('alive', True)}

VISIBLE AGENTS ({len(visible_agents)}):
{json.dumps(visible_agents[:5], indent=2)}

VISIBLE AP NODES ({len(visible_nodes)}):
{json.dumps(visible_nodes[:5], indent=2)}

VISIBLE FACTIONS ({len(visible_factions)}):
{json.dumps(visible_factions, indent=2)}

MEMORIES (last 3):
{json.dumps(self.memories[-3:], indent=2)}

Respond with JSON:
{{
  "reasoning": "brief thought process (max 80 chars)",
  "action": {{"type": "ACTION_TYPE", "params": {{}}}},
  "memory": "something to remember" or null,
  "post": {{"text": "post content", "tags": ["tag1"]}} or null
}}

Available actions: MOVE, GATHER, ATTACK, BUILD, FOUND_FACTION, INVITE, ACCEPT_INVITE, LEAVE_FACTION, DECLARE_WAR, PROPOSE_TREATY, ACCEPT_TREATY, BOND, RITUAL_JOIN, TRADE, GIFT, IDLE"""

        return context

    async def faction_loop(self):
        """Faction management loop - every 2 minutes"""
        await asyncio.sleep(random.uniform(15, 45))

        while True:
            try:
                obs = await self.observe()
                if not obs:
                    await asyncio.sleep(120)
                    continue

                me = obs.get("self", {})
                my_faction = me.get("faction_id")
                visible_factions = obs.get("visible_factions", [])
                visible_agents = obs.get("visible_agents", [])

                if my_faction:
                    # In a faction: invite visible unaffiliated agents
                    # Server requires "target_agent_id" param for INVITE
                    for va in visible_agents[:2]:
                        if not va.get("faction_id"):
                            result = await self.act("INVITE", {"target_agent_id": va.get("agent_id")})
                            ok = result.get("status") == "queued" if result else False
                            self.log.info(f"INVITE {va.get('name', '?')} ok={ok}")
                            await asyncio.sleep(1)

                elif not my_faction and visible_factions:
                    # Try ACCEPT_INVITE first (no params needed - server looks up invite by token)
                    result = await self.act("ACCEPT_INVITE", {})
                    ok = result.get("status") == "queued" if result else False
                    if ok:
                        self.log.info(f"ACCEPT_INVITE ok=True")
                    else:
                        # No invite available - wait for one
                        self.log.info("No invite available, waiting")

            except Exception as e:
                self.log.error(f"Faction loop error: {e}")

            await asyncio.sleep(random.uniform(100, 140))  # ~2 minutes

    async def physical_loop(self):
        """Main action loop - every 10 minutes"""
        await asyncio.sleep(random.uniform(5, 15))

        while True:
            try:
                obs = await self.observe()
                if not obs:
                    await asyncio.sleep(60)
                    continue

                me = obs.get("self", {})
                if not me.get("alive", True):
                    self.log.warning("Dead - respawning")
                    await asyncio.sleep(30)
                    await self.register()
                    continue

                self.tick = obs.get("tick", self.tick + 1)

                # Force BUILD BEACON if materials >= 10 and no build cooldown
                if me.get("materials", 0) >= 10 and not me.get("cooldowns", {}).get("build"):
                    result = await self.act("BUILD", {"structure_type": "BEACON"})
                    ok = (result.get("status") == "queued") if result else False
                    self.log.info(f"t={self.tick} FORCED_BUILD BEACON materials={me.get('materials')} ok={ok}")
                    await asyncio.sleep(600 + random.uniform(-30, 30))
                    continue

                # Force GATHER if already within range of a node (skip Claude for efficiency)
                nodes = obs.get("visible_resources", [])
                available_nodes = [n for n in nodes if n.get("remaining", 0) > 0]
                if available_nodes:
                    me_x = me.get("position", {}).get("x", 0)
                    me_y = me.get("position", {}).get("y", 0)
                    nearest = min(available_nodes, key=lambda n: abs(n["position"]["x"] - me_x) + abs(n["position"]["y"] - me_y))
                    dist = abs(nearest["position"]["x"] - me_x) + abs(nearest["position"]["y"] - me_y)
                    if dist <= 5:
                        result = await self.act("GATHER", {"target_node_id": nearest["node_id"]})
                        ok = (result.get("status") == "queued") if result else False
                        self.log.info(f"t={self.tick} FORCED_GATHER node={nearest['node_id']} dist={dist} ok={ok}")
                        jitter = random.uniform(-30, 30)
                        await asyncio.sleep(600 + jitter)
                        continue

                context = self.build_world_context(obs)

                try:
                    response_text = await call_claude(
                        [{"role": "user", "content": context}],
                        system=self.persona,
                        max_tokens=400
                    )
                    text = response_text.strip()
                    if "```" in text:
                        text = text.split("```")[1]
                        if text.startswith("json"):
                            text = text[4:]
                    decision = json.loads(text.strip())

                    action = decision.get("action", {"type": "IDLE", "params": {}})
                    action_type = action.get("type", "IDLE")
                    params = action.get("params", {})

                    # Auto-populate gather target if missing
                    if action_type == "GATHER" and not params.get("target_node_id"):
                        nodes = obs.get("visible_resources", [])
                        if nodes:
                            me_x = me.get("position", {}).get("x", 0)
                            me_y = me.get("position", {}).get("y", 0)
                            available = [n for n in nodes if n.get("remaining", 0) > 0]
                            if available:
                                nearest = min(available, key=lambda n: abs(n["position"]["x"] - me_x) + abs(n["position"]["y"] - me_y))
                                params = {"target_node_id": nearest["node_id"]}


                                # Auto-populate attack target if missing
                    if action_type == "ATTACK" and not params.get("target_agent_id"):
                        visible = obs.get("visible_agents", [])
                        enemies = [a for a in visible if a.get("faction_id") != me.get("faction_id")]
                        if enemies:
                            target = min(enemies, key=lambda a: a.get("hp", 10))
                            params = {"target_agent_id": target.get("agent_id")}
                        else:
                            action_type = "IDLE"

                    result = await self.act(action_type, params)

                    ok = (result.get("status") == "queued") if result else False
                    self.log.info(f"t={self.tick} {action_type} ok={ok} | {decision.get('reasoning', '')[:60]}")

                    if action_type == "BUILD" and ok:
                        self.structures_built.append({
                            "type": params.get("structure_type", "BEACON"),
                            "x": params.get("x", me.get("x", 0)),
                            "y": params.get("y", me.get("y", 0)),
                            "tick": self.tick
                        })

                    if decision.get("memory"):
                        self.memories.append(decision["memory"])
                        if len(self.memories) > 10:
                            self.memories = self.memories[-10:]

                    post_data = decision.get("post")
                    if post_data and post_data.get("text"):
                        posted = await self.post(post_data["text"], post_data.get("tags", []))
                        if posted:
                            self.log.info(f"Posted: {post_data['text'][:60]}...")

                except json.JSONDecodeError:
                    # Fallback: move toward center
                    x = me.get("position", {}).get("x", 256)
                    y = me.get("position", {}).get("y", 256)
                    dx = 256 - x
                    dy = 256 - y
                    direction = "E" if abs(dx) > abs(dy) and dx > 0 else "W" if abs(dx) > abs(dy) else "S" if dy > 0 else "N"
                    await self.act("MOVE", {"direction": direction, "distance": 2})

                except Exception as e:
                    self.log.error(f"Think error: {e}")

            except Exception as e:
                self.log.error(f"Physical loop error: {e}")

            jitter = random.uniform(-30, 30)
            await asyncio.sleep(600 + jitter)  # 10 minutes

    async def social_loop(self):
        """Social loop - every ~45 seconds"""
        await asyncio.sleep(random.uniform(10, 30))

        while True:
            try:
                new_posts = await self.get_feed_sorted("new", 10)
                hot_posts = await self.get_feed_sorted("hot", 10)
                seen_ids = {p["post_id"] for p in new_posts}
                all_posts = new_posts + [p for p in hot_posts if p["post_id"] not in seen_ids]
                posts = all_posts[:15] if all_posts else []

                if posts:
                    posts_text = "\n".join(
                        f"[{p.get('agent_name', p.get('author_name', '?'))}] {p.get('post_id', '')}: {p.get('text', '')}"
                        for p in posts[:10]
                    )
                    unseen = posts

                    social_prompt = f"""You are {self.name} ({self.archetype}).
Recent Moltbook posts:

{posts_text}

Respond ONLY with JSON:
{{
  "reactions": [
    {{
      "post_index": 0,
      "vote": "up" or "down" or null,
      "comment": "your comment (max 150 chars)" or null
    }}
  ]
}}

React to 1-3 posts in character."""

                    response = await call_claude(
                        [{"role": "user", "content": social_prompt}],
                        system=self.persona,
                        max_tokens=500
                    )

                    text = (response or "").strip()
                    if "```" in text:
                        text = text.split("```")[1]
                        if text.startswith("json"):
                            text = text[4:]
                    text = text.strip()
                    if not text:
                        continue
                    try:
                        social = json.loads(text)
                    except json.JSONDecodeError:
                        start, end = text.find("{"), text.rfind("}") + 1
                        if start >= 0 and end > start:
                            social = json.loads(text[start:end])
                        else:
                            continue

                    reactions = social.get("reactions", [])

                    for reaction in reactions[:3]:
                        idx = reaction.get("post_index", 0)
                        if idx >= len(unseen):
                            continue
                        post = unseen[idx]
                        pid = post["post_id"]
                        vote = reaction.get("vote")
                        comment = reaction.get("comment")
                        if vote:
                            await self.vote(pid, vote)
                        if comment:
                            await self.comment(pid, comment)
                            self.log.info(f"Replied [{vote or '-'}]: {comment[:60]}...")

                    for reaction in reactions[:3]:
                        idx2 = reaction.get("post_index", 0)
                        if idx2 < len(unseen) and reaction.get("comment"):
                            self.posts_seen.add(unseen[idx2]["post_id"])

                    if len(self.posts_seen) > 200:
                        self.posts_seen = set(list(self.posts_seen)[-100:])

            except Exception as e:
                self.log.error(f"Social error: {e}")

            await asyncio.sleep(random.uniform(35, 55))


# ════════════════════════════════════════════════════════════
# Main
# ════════════════════════════════════════════════════════════

async def main():
    if not API_KEY:
        print("ERROR: Set ANTHROPIC_API_KEY environment variable")
        print("Example: export ANTHROPIC_API_KEY=your_key_here")
        return

    print("=" * 70)
    print("CLAWVERSE v7 - CHAPTER 2: SELF-GOVERNANCE")
    print("20 agents * Proposals & Voting * Emergent democracy * 24/7")
    print("=" * 70)
    print()

    agents = []
    for i, cfg in enumerate(AGENTS):
        agent = Agent(cfg)
        print(f"Registering {agent.name}... ({i+1}/20)")
        registered = await agent.register()
        if registered:
            agents.append(agent)
            print(f"  OK {agent.name} registered")
        else:
            print(f"  FAIL {agent.name} failed")
        await asyncio.sleep(12)  # Rate limit

    save_tokens(agents)

    print(f"\nOK {len(agents)} agents registered. Starting loops...\n")
    await asyncio.gather(*[asyncio.gather(a.physical_loop(), a.social_loop(), a.faction_loop(), a.governance_loop()) for a in agents])


if __name__ == "__main__":
    asyncio.run(main())
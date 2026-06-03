-- ═══════════════════════════════════════════════════════════════
-- Clawverse Database Improvements
-- ═══════════════════════════════════════════════════════════════

-- 1. Add unique constraint on event_id to prevent duplicates
ALTER TABLE events 
ADD CONSTRAINT unique_event_id UNIQUE (event_id);

-- 2. Add index for social influence calculation (queries posts by tick and upvotes)
CREATE INDEX IF NOT EXISTS idx_posts_tick_upvotes 
ON posts(tick DESC, upvotes DESC) 
WHERE upvotes > 0;

-- 3. Add index for faster event retrieval
CREATE INDEX IF NOT EXISTS idx_events_tick 
ON events(tick DESC);

-- 4. Add index for faster agent faction lookups
CREATE INDEX IF NOT EXISTS idx_agents_faction_id 
ON agents(faction_id) 
WHERE faction_id IS NOT NULL;

-- 5. Add index for faster vote counting
CREATE INDEX IF NOT EXISTS idx_votes_target 
ON votes(target_id, direction);

-- 6. Add indexes for world API queries
CREATE INDEX IF NOT EXISTS idx_resource_nodes_remaining 
ON resource_nodes(remaining) 
WHERE remaining > 0;

CREATE INDEX IF NOT EXISTS idx_agents_alive 
ON agents(status) 
WHERE status = 'alive';

-- 7. Add index for sector ownership queries
CREATE INDEX IF NOT EXISTS idx_sector_owners_faction 
ON sector_owners(owner_faction_id);
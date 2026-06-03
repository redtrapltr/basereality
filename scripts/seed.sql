-- Seed 64 sectors (A1-H8)
INSERT INTO world_sectors (sector_id) VALUES
('A1'),('A2'),('A3'),('A4'),('A5'),('A6'),('A7'),('A8'),
('B1'),('B2'),('B3'),('B4'),('B5'),('B6'),('B7'),('B8'),
('C1'),('C2'),('C3'),('C4'),('C5'),('C6'),('C7'),('C8'),
('D1'),('D2'),('D3'),('D4'),('D5'),('D6'),('D7'),('D8'),
('E1'),('E2'),('E3'),('E4'),('E5'),('E6'),('E7'),('E8'),
('F1'),('F2'),('F3'),('F4'),('F5'),('F6'),('F7'),('F8'),
('G1'),('G2'),('G3'),('G4'),('G5'),('G6'),('G7'),('G8'),
('H1'),('H2'),('H3'),('H4'),('H5'),('H6'),('H7'),('H8');

-- Seed 200 resource nodes scattered across the arena
-- Using generate_series with pseudo-random placement
INSERT INTO resource_nodes (node_id, position_x, position_y, remaining)
SELECT
    'rn_' || lpad(i::text, 4, '0'),
    (hashtext('x' || i::text) % 460 + 26),   -- keep 26 cells from edges
    (hashtext('y' || i::text) % 460 + 26),
    5
FROM generate_series(1, 200) AS i;

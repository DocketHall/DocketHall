-- Spending Approvals is off on a new site too.
INSERT INTO core_modules (module_id, enabled) VALUES ('spending', true) ON CONFLICT (module_id) DO UPDATE SET enabled = true;

-- Pick-a-Spot is off on a new site. This turns it on, with a few spots for sale, so that its pages can be checked.
INSERT INTO core_modules (module_id, enabled) VALUES ('spots', true) ON CONFLICT (module_id) DO UPDATE SET enabled = true;
INSERT INTO spot_maps (name) VALUES ('Lake storage');
INSERT INTO spot_groups (map_id, label, pos_row, pos_col) SELECT id, 'Rack ' || n, 1, n FROM spot_maps, generate_series(1, 2) n;
INSERT INTO spots (map_id, group_id, label, row_num, col_num)
SELECT g.map_id, g.id, g.pos_col || '-' || n, 1, n FROM spot_groups g, generate_series(1, 4) n;
INSERT INTO spot_periods (name, sales_open_at, starts_at, ends_at, price_cents, hold_minutes, pay_later_days, waiver_text)
VALUES ('Next season', now() - interval '1 minute', now() + interval '30 days', now() + interval '390 days', 15000, 10, 7, 'I agree.');
INSERT INTO spot_period_maps (period_id, map_id) SELECT p.id, m.id FROM spot_periods p, spot_maps m;
-- A second season on two places that each say what they are for. The reservation task uses its spots, so that what
-- it does never shows on the pages of the first one.
WITH places AS (
  INSERT INTO spot_maps (name, description, sort_order, group_style, scene_above)
  VALUES ('North dock', 'Canoes and kayaks up to 14 feet.', 1, 'rack', 'lake'), ('South dock', 'Paddle boards only.', 2, '', '') RETURNING id
), racks AS (
  INSERT INTO spot_groups (map_id, label, pos_row, pos_col) SELECT id, 'Row ' || n, 1, n FROM places, generate_series(1, 2) n RETURNING id, map_id, pos_col
), numbered AS (
  INSERT INTO spots (map_id, group_id, label, row_num, col_num) SELECT map_id, id, pos_col || '-' || n, 1, n FROM racks, generate_series(1, 4) n
), season AS (
  INSERT INTO spot_periods (name, sales_open_at, starts_at, ends_at, price_cents, hold_minutes, pay_later_days, waiver_text)
  VALUES ('Dock season', now() - interval '1 minute', now() + interval '30 days', now() + interval '390 days', 9000, 10, 7, 'I agree.') RETURNING id
)
INSERT INTO spot_period_maps (period_id, map_id) SELECT season.id, places.id FROM season, places;
-- A resident whose email is confirmed, because My Account shows bills and spot rentals to nobody else, and a copy that
-- sends no mail cannot confirm one. This password opens nothing: samples.js gives the account a new one.
INSERT INTO users (username, email, first_name, last_name, password_hash, role, email_verified)
VALUES ('sample-resident', 'resident@example.com', 'Sam', 'Sample', '', 'applicant', true)
ON CONFLICT (username) DO UPDATE SET email_verified = true;

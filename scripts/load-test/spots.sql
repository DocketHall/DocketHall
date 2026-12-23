-- Pick-a-Spot with 400 spots on one map, on sale since a minute ago and paid for later.
INSERT INTO core_modules (module_id, enabled) VALUES ('spots', true) ON CONFLICT (module_id) DO UPDATE SET enabled = true;
INSERT INTO spot_maps (name) VALUES ('Lake storage');
INSERT INTO spot_groups (map_id, label, pos_row, pos_col) SELECT id, 'Rack ' || n, 1, n FROM spot_maps, generate_series(1, 4) n;
INSERT INTO spots (map_id, group_id, label, row_num, col_num)
SELECT g.map_id, g.id, g.pos_col || '-' || n, 1 + (n - 1) / 10, 1 + (n - 1) % 10 FROM spot_groups g, generate_series(1, 100) n;
INSERT INTO spot_periods (name, sales_open_at, starts_at, ends_at, price_cents, hold_minutes, pay_later_days, waiver_text)
VALUES ('Next season', now() - interval '1 minute', now() + interval '30 days', now() + interval '390 days', 15000, 10, 7, 'I agree.');
INSERT INTO spot_period_maps (period_id, map_id) SELECT p.id, m.id FROM spot_periods p, spot_maps m;

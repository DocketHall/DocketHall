# Copyright 2026 Ryan Hankins
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as
# published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

"""The tables of Pick-a-Spot."""

TABLES = """
CREATE EXTENSION IF NOT EXISTS btree_gist WITH SCHEMA public;

CREATE TABLE spot_maps (
    id             BIGSERIAL PRIMARY KEY,
    name           TEXT NOT NULL UNIQUE,
    description    TEXT NOT NULL DEFAULT '',
    permit_type_id BIGINT,
    is_active      BOOLEAN NOT NULL DEFAULT TRUE,
    sort_order     INTEGER NOT NULL DEFAULT 0,
    scene_above    TEXT NOT NULL DEFAULT ''
        CONSTRAINT spot_maps_scene_above_allowed CHECK (scene_above IN ('', 'lake', 'road')),
    scene_below    TEXT NOT NULL DEFAULT ''
        CONSTRAINT spot_maps_scene_below_allowed CHECK (scene_below IN ('', 'lake', 'road')),
    group_style    TEXT NOT NULL DEFAULT ''
        CONSTRAINT spot_maps_group_style_allowed CHECK (group_style IN ('', 'rack')),
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX spot_maps_name_any_case_uniq ON spot_maps (LOWER(name)) WHERE name <> '';

CREATE TABLE spot_groups (
    id          BIGSERIAL PRIMARY KEY,
    map_id      BIGINT NOT NULL REFERENCES spot_maps(id) ON DELETE CASCADE,
    label       TEXT NOT NULL DEFAULT '',
    pos_row     INTEGER NOT NULL DEFAULT 1,
    pos_col     INTEGER NOT NULL DEFAULT 1,
    price_cents INTEGER
        CONSTRAINT spot_groups_price_cents_not_negative CHECK (price_cents >= 0)
);
CREATE INDEX spot_groups_map_idx ON spot_groups (map_id);

CREATE TABLE spots (
    id         BIGSERIAL PRIMARY KEY,
    map_id     BIGINT NOT NULL REFERENCES spot_maps(id) ON DELETE CASCADE,
    group_id   BIGINT NOT NULL REFERENCES spot_groups(id) ON DELETE CASCADE,
    label      TEXT NOT NULL,
    row_num    INTEGER NOT NULL DEFAULT 1,
    col_num    INTEGER NOT NULL DEFAULT 1,
    is_blocked BOOLEAN NOT NULL DEFAULT FALSE,
    UNIQUE (map_id, label)
);
CREATE INDEX spots_group_idx ON spots (group_id);
CREATE UNIQUE INDEX spots_label_any_case_uniq ON spots (map_id, LOWER(label)) WHERE label <> '';

CREATE TABLE spot_periods (
    id                     BIGSERIAL PRIMARY KEY,
    name                   TEXT NOT NULL,
    sales_open_at          TIMESTAMPTZ NOT NULL,
    sales_close_at         TIMESTAMPTZ,
    starts_at              TIMESTAMPTZ NOT NULL,
    ends_at                TIMESTAMPTZ NOT NULL,
    price_cents            INTEGER NOT NULL DEFAULT 0
        CONSTRAINT spot_periods_price_cents_not_negative CHECK (price_cents >= 0),
    hold_minutes           INTEGER NOT NULL DEFAULT 10,
    fields                 JSONB NOT NULL DEFAULT '[]'::jsonb,
    waiver_text            TEXT NOT NULL DEFAULT '',
    address_required       BOOLEAN NOT NULL DEFAULT FALSE,
    attachment_required    BOOLEAN NOT NULL DEFAULT FALSE,
    attachment_label       TEXT NOT NULL DEFAULT '',
    is_active              BOOLEAN NOT NULL DEFAULT TRUE,
    pay_later_days         INTEGER NOT NULL DEFAULT 0,
    pay_later_instructions TEXT NOT NULL DEFAULT '',
    residents_only         BOOLEAN NOT NULL DEFAULT FALSE,
    household_limit        INTEGER NOT NULL DEFAULT 0
        CONSTRAINT spot_periods_household_limit_not_negative CHECK (household_limit >= 0),
    -- The public address, /reserve/<link_name>. Blank means it is made from the name.
    link_name              TEXT NOT NULL DEFAULT '',
    created_at             TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT spot_periods_ends_at_after_start CHECK (ends_at > starts_at),
    CONSTRAINT spot_periods_sales_open_at_before_end CHECK (sales_open_at < ends_at),
    CONSTRAINT spot_periods_sales_close_at_after_open CHECK (sales_close_at > sales_open_at)
);

CREATE TABLE spot_period_maps (
    id        BIGSERIAL PRIMARY KEY,
    period_id BIGINT NOT NULL REFERENCES spot_periods(id) ON DELETE CASCADE,
    map_id    BIGINT NOT NULL REFERENCES spot_maps(id) ON DELETE CASCADE,
    UNIQUE (period_id, map_id)
);

CREATE TABLE spot_orders (
    id                   BIGSERIAL PRIMARY KEY,
    order_number         TEXT NOT NULL UNIQUE,
    period_id            BIGINT NOT NULL REFERENCES spot_periods(id) ON DELETE RESTRICT,
    buyer_name           TEXT NOT NULL,
    buyer_email          TEXT NOT NULL DEFAULT '',
    buyer_phone          TEXT NOT NULL DEFAULT '',
    buyer_address        TEXT NOT NULL DEFAULT '',
    total_cents          INTEGER NOT NULL DEFAULT 0
        CONSTRAINT spot_orders_total_cents_not_negative CHECK (total_cents >= 0),
    status               TEXT NOT NULL DEFAULT 'held'
        CONSTRAINT spot_orders_status_allowed CHECK (status IN (
            'held', 'confirmed', 'expired', 'cancelled', 'awaiting_payment'
        )),
    payment_status       TEXT NOT NULL DEFAULT 'unpaid'
        CONSTRAINT spot_orders_payment_status_allowed CHECK (payment_status IN (
            'unpaid', 'paid', 'partial_refund', 'refunded'
        )),
    payment_method       TEXT NOT NULL DEFAULT '',
    payment_ref          TEXT NOT NULL DEFAULT '',
    hold_expires_at      TIMESTAMPTZ,
    attachment_key       TEXT NOT NULL DEFAULT '',
    attachment_name      TEXT NOT NULL DEFAULT '',
    waiver_text          TEXT NOT NULL DEFAULT '',
    waiver_accepted_at   TIMESTAMPTZ,
    details_completed_at TIMESTAMPTZ,
    created_by           TEXT NOT NULL DEFAULT '',
    created_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
    paid_at              TIMESTAMPTZ,
    client_key           TEXT NOT NULL DEFAULT '',
    confirm_token_hash   TEXT NOT NULL DEFAULT '',
    household_key        TEXT NOT NULL DEFAULT ''
);
CREATE INDEX spot_orders_hold_idx ON spot_orders (status, hold_expires_at);
CREATE INDEX spot_orders_period_idx ON spot_orders (period_id);
CREATE INDEX spot_orders_client_idx ON spot_orders (client_key) WHERE client_key <> '';
CREATE INDEX spot_orders_token_idx ON spot_orders (confirm_token_hash) WHERE confirm_token_hash <> '';
CREATE INDEX spot_orders_household_idx ON spot_orders (period_id, household_key) WHERE household_key <> '';

CREATE TABLE spot_bookings (
    id             BIGSERIAL PRIMARY KEY,
    order_id       BIGINT NOT NULL REFERENCES spot_orders(id) ON DELETE CASCADE,
    spot_id        BIGINT NOT NULL REFERENCES spots(id) ON DELETE RESTRICT,
    starts_at      TIMESTAMPTZ NOT NULL,
    ends_at        TIMESTAMPTZ NOT NULL,
    answers        JSONB NOT NULL DEFAULT '{}'::jsonb,
    price_cents    INTEGER NOT NULL DEFAULT 0
        CONSTRAINT spot_bookings_price_cents_not_negative CHECK (price_cents >= 0),
    refunded_cents INTEGER NOT NULL DEFAULT 0
        CONSTRAINT spot_bookings_refunded_cents_not_negative CHECK (refunded_cents >= 0),
    status         TEXT NOT NULL DEFAULT 'held'
        CONSTRAINT spot_bookings_status_allowed CHECK (status IN ('held', 'confirmed', 'expired', 'cancelled')),
    tag_number     TEXT NOT NULL DEFAULT '',
    permit_id      BIGINT,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT spot_bookings_no_overlap EXCLUDE USING gist (spot_id WITH =, tstzrange(starts_at, ends_at) WITH &&) WHERE (status IN ('held', 'confirmed')),
    CONSTRAINT spot_bookings_ends_at_after_start CHECK (ends_at > starts_at)
);
CREATE INDEX spot_bookings_order_idx ON spot_bookings (order_id);
CREATE INDEX spot_bookings_spot_idx ON spot_bookings (spot_id);
CREATE INDEX spot_bookings_permit_idx ON spot_bookings (permit_id) WHERE permit_id IS NOT NULL;
"""

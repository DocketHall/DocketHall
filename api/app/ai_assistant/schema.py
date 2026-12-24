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

"""The tables of the AI assistant."""

from ..migrations import Migration

TABLES = """
CREATE TABLE ai_daily_usage (
    usage_date         DATE PRIMARY KEY,
    prompt_tokens      BIGINT NOT NULL DEFAULT 0,
    output_tokens      BIGINT NOT NULL DEFAULT 0,
    request_count      INTEGER NOT NULL DEFAULT 0,
    estimated_cost_usd DOUBLE PRECISION NOT NULL DEFAULT 0,
    updated_at         TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE ai_consumed_confirm_tokens (
    jti        TEXT PRIMARY KEY,
    expires_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX ai_consumed_confirm_tokens_exp_idx ON ai_consumed_confirm_tokens (expires_at);
"""

MIGRATIONS: tuple[Migration, ...] = (
    Migration(
        "0001",
        "what residents' questions cost",
        "ALTER TABLE ai_daily_usage ADD COLUMN public_cost_usd DOUBLE PRECISION NOT NULL DEFAULT 0",
    ),
)

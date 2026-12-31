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

"""Changes to the tables of Pick-a-Spot since they were first released."""
from ...migrations import Migration

MIGRATIONS: tuple[Migration, ...] = (
    Migration(
        version="0001",
        name="map_scenes",
        up="""
        ALTER TABLE spot_maps ADD CONSTRAINT spot_maps_scene_above_allowed CHECK (scene_above IN ('', 'lake', 'road'));
        ALTER TABLE spot_maps ADD CONSTRAINT spot_maps_scene_below_allowed CHECK (scene_below IN ('', 'lake', 'road'));
        """,
    ),
)

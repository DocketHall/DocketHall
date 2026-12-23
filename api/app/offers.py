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


"""What one module offers to the others.

A module may be off, or not in the app at all, so another never imports it. It asks ``registry.find_offer`` for the
kind of offer it wants, and does without when the answer is None. Each kind is a class here, with the functions it is
made of and the types they take. The module that offers it lists one in ``CivicModule.offers``.
"""
from __future__ import annotations


class Offer:
    """One kind of offer. Make each a frozen dataclass."""

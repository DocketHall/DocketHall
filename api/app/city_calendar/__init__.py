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

"""The City Calendar and Reservations & Rentals modules, a group of files for each.

- City Calendar: ``event_*.py``, ``events.py``, ``public_month.py`` and ``meetings.py``.
- Reservations & Rentals: every other file but ``routes.py``. ``program*.py`` are the recreation programs.

The calendar shows what is booked, so it uses two things of the rentals: ``bookings.public_bookings``, and
``FacilityOut`` and ``BookedSlotOut`` in ``rental_answers``. The rentals import nothing of the calendar. They share
its permission, ``calendar.manage``, its choice of who is emailed and its staff screen. ``meetings.py`` is the only
file that asks for council meetings.

Import the file you need. This file imports none of them, so that using one
feature's rules does not load the calendar routes.
"""

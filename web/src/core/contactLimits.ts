/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU Affero General Public License for more details.
 *
 * You should have received a copy of the GNU Affero General Public License
 * along with this program.  If not, see <https://www.gnu.org/licenses/>.
 */

// As in api/app/bounded_types.py and api/app/field_errors.py. tests/rules/test_input_rules.py compares them.
export const EMAIL_LENGTH = 254;
export const PHONE_LENGTH = 60;

/** The server refuses a form with neither and marks both fields. */
export const CONTACT_NEEDED = 'Enter an email address or a phone number, so that the city can reply to you';

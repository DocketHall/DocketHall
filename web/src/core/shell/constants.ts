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

// Shown only in the full menu. Modules list theirs as `advancedSections`.
export const ADVANCED_SECTIONS = new Set(['license-fees', 'integrations', 'pdf-accessibility', 'sla-rules', 'audit']);

// Matches validate_password_strength() in the API, which asks more of staff accounts.
export const PRIVILEGED_ROLES = new Set(['admin', 'admin_staff', 'non_admin_staff', 'council_member']);

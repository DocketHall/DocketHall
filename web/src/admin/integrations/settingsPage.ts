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

import type { StatusLine } from './types.js';

/** What is typed in a section stays while another tab of this page is shown. */
export const SETTINGS_PAGE = { within: '/app/integrations' };

export const SETTINGS_FAILED = { fallback: 'Could not load these settings.' };

export const NO_STATUS: StatusLine = { text: '', isError: false };

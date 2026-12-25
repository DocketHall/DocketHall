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

/**
 * How a request for an accessible version names a records response. The end of the request number opens the
 * file without signing in, so it is left out of what other staff see.
 */
export function responseFileTitle(request: { request_number?: string; fulfillment_filename?: string }) {
  const number = String(request.request_number || '').split('-').slice(0, 3).join('-');
  return `${request.fulfillment_filename} (response to records request ${number})`;
}

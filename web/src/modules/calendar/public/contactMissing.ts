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

import { validationError } from '../../../core/http.js';

/** The error for a form with neither an email address nor a phone number. The server refuses it too. */
export function contactMissing(emailField: string, phoneField: string) {
  return validationError([
    { loc: ['body', emailField], msg: 'Enter an email address or a phone number, so staff can answer you.' },
    { loc: ['body', phoneField], msg: '' },
  ]);
}

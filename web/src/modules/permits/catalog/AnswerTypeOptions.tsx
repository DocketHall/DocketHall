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

/** The choices of how a question on a permit form is answered. */
export default function AnswerTypeOptions() {
  return (
    <>
      <option value="text">Short Text</option>
      <option value="textarea">Long Text</option>
      <option value="yes_no_explain">Yes / No + Explain</option>
      <option value="impervious_table">Impervious Surface Table</option>
      <option value="number">Number</option>
      <option value="date">Date</option>
      <optgroup label="About the person applying">
        <option value="name">Applicant&rsquo;s Name</option>
        <option value="email">Applicant&rsquo;s Email</option>
        <option value="phone">Applicant&rsquo;s Phone</option>
        <option value="address">Applicant&rsquo;s Address</option>
      </optgroup>
    </>
  );
}

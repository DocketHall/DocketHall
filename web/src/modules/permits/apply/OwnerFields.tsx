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

import RequiredMark from '../../../core/RequiredMark.jsx';
import type { Application, ApplicationForm } from './application.js';
import type { Labels } from './applicationLabels.js';

export default function OwnerFields({ form, answers, isReq, labels, defaultName }: {
  form: ApplicationForm; answers: Application; isReq: (field: string) => boolean; labels: Labels; defaultName: string;
}) {
  const myName = answers.applicant_name.trim() || defaultName;
  return (
    <div className="field">
      <label htmlFor="perm-owner">{labels.owner_name}{isReq('owner_name') && <RequiredMark />}</label>
      <input id="perm-owner" maxLength={500} required={isReq('owner_name')} {...form.register('owner_name')} />
      {myName && answers.owner_name.trim() !== myName && (
        <div>
          <button type="button" className="link-btn" onClick={() => form.set('owner_name', myName)}>Use my name</button>
        </div>
      )}
    </div>
  );
}

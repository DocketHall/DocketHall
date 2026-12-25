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

import React from 'react';
import RequiredMark from '../../../core/RequiredMark.jsx';
import type { ApplicationForm } from './useApplicationFields.js';
import type { Labels } from './applicationLabels.js';

export default function OwnerFields({ form, isReq, labels, defaultName }: {
  form: ApplicationForm; isReq: (field: string) => boolean; labels: Labels; defaultName: string;
}) {
  const { ownerName, applicantName, setOwnerName } = form;
  const myName = applicantName.trim() || defaultName;
  return (
    <div className="field">
      <label htmlFor="perm-owner">{labels.owner_name}{isReq('owner_name') && <RequiredMark />}</label>
      <input id="perm-owner" name="owner_name" maxLength={500} required={isReq('owner_name')} value={ownerName} onChange={(e) => setOwnerName(e.target.value)} />
      {myName && ownerName.trim() !== myName && (
        <div>
          <button type="button" className="link-btn" onClick={() => setOwnerName(myName)}>Use my name</button>
        </div>
      )}
    </div>
  );
}

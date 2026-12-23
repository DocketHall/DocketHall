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

export default function OwnerFields({ form, isReq, defaultName }) {
  const { parcelId, ownerName, estValue, applicantName, setParcelId, setOwnerName, setEstValue } = form;
  const myName = applicantName.trim() || defaultName;
  return (
    <div className="row" style={{ marginBottom: '.75rem' }}>
      <div className="field" style={{ flex: 1, minWidth: '160px' }}>
        <label htmlFor="perm-parcel">Parcel Number{isReq('parcel_id') ? ' (required)' : ''}</label>
        <input id="perm-parcel" required={isReq('parcel_id')} value={parcelId} onChange={(e) => setParcelId(e.target.value)} />
      </div>
      <div className="field" style={{ flex: 1, minWidth: '180px' }}>
        <div className="between" style={{ gap: '.5rem', marginBottom: '.25rem' }}>
          <label htmlFor="perm-owner" style={{ margin: 0 }}>Owner Name{isReq('owner_name') ? ' (required)' : ''}</label>
          {myName && ownerName.trim() !== myName && (
            <button
              type="button"
              className="link-btn"
              style={{ fontSize: '.78rem' }}
              onClick={() => setOwnerName(myName)}
            >
              Use my name
            </button>
          )}
        </div>
        <input id="perm-owner" autoComplete="name" required={isReq('owner_name')} value={ownerName} onChange={(e) => setOwnerName(e.target.value)} />
      </div>
      <div className="field" style={{ flex: 1, minWidth: '150px' }}>
        <label htmlFor="perm-value">Estimated Project Value{isReq('estimated_value') ? ' (required)' : ''}</label>
        <input id="perm-value" required={isReq('estimated_value')} placeholder="e.g. $15,000" value={estValue} onChange={(e) => setEstValue(e.target.value)} />
      </div>
    </div>
  );
}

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

/** The connection settings for an external bucket. */
export default function S3Fields({ policy, setPolicy }) {
  return (
    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: '.65rem' }}>
      <div>
        <label htmlFor="bk-s3-endpoint" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>S3 Endpoint Host</label>
        <input
          id="bk-s3-endpoint"
          placeholder="s3.amazonaws.com"
          value={policy.s3_endpoint}
          onChange={(e) => { const { value } = e.target; setPolicy((p) => ({ ...p, s3_endpoint: value })); }}
        />
      </div>
      <div>
        <label htmlFor="bk-s3-bucket" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>S3 Bucket</label>
        <input
          id="bk-s3-bucket"
          placeholder="city-backups"
          value={policy.s3_bucket}
          onChange={(e) => { const { value } = e.target; setPolicy((p) => ({ ...p, s3_bucket: value })); }}
        />
      </div>
      <div>
        <label htmlFor="bk-s3-ak" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Access Key</label>
        <input
          id="bk-s3-ak"
          value={policy.s3_access_key}
          onChange={(e) => { const { value } = e.target; setPolicy((p) => ({ ...p, s3_access_key: value })); }}
        />
      </div>
      <div>
        <label htmlFor="bk-s3-sk" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>
          Secret Key {policy.has_s3_secret ? '(saved)' : ''}
        </label>
        <input
          id="bk-s3-sk"
          type="password"
          autoComplete="new-password"
          placeholder={policy.has_s3_secret ? '••••••••' : 'Enter secret key'}
          value={policy.s3_secret_key}
          onChange={(e) => { const { value } = e.target; setPolicy((p) => ({ ...p, s3_secret_key: value })); }}
        />
      </div>
    </div>
  );
}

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
import type { OffsiteForm } from './useOffsiteForm.js';

interface S3FieldsProps {
  form: OffsiteForm;
  hasSecret: boolean;
}

/** The connection settings for an external bucket. */
export default function S3Fields({ form, hasSecret }: S3FieldsProps) {
  return (
    <div className="card-grid">
      <div>
        <label htmlFor="bk-s3-endpoint" className="muted hint-label">S3 Endpoint Host</label>
        <input
          id="bk-s3-endpoint"
          placeholder="s3.amazonaws.com"
          {...form.register('s3_endpoint')}
        />
      </div>
      <div>
        <label htmlFor="bk-s3-bucket" className="muted hint-label">S3 Bucket</label>
        <input
          id="bk-s3-bucket"
          placeholder="city-backups"
          {...form.register('s3_bucket')}
        />
      </div>
      <div>
        <label htmlFor="bk-s3-ak" className="muted hint-label">Access Key</label>
        <input
          id="bk-s3-ak"
          {...form.register('s3_access_key')}
        />
      </div>
      <div>
        <label htmlFor="bk-s3-sk" className="muted hint-label">
          Secret Key {hasSecret ? '(saved)' : ''}
        </label>
        <input
          id="bk-s3-sk"
          type="password"
          autoComplete="new-password"
          placeholder={hasSecret ? '••••••••' : 'Enter secret key'}
          {...form.register('s3_secret_key')}
        />
      </div>
    </div>
  );
}

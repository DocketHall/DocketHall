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

import { useState } from 'react';
import FormError from '../../../core/FormError.jsx';
import { api } from '../../../core/api.js';

export default function ContractorDocUpload({ c, inputPrefix, docCategory, setDocCategory, load, showToast }) {
  const [uploadError, setUploadError] = useState(null);
  return (
    <div className="u-display-flex u-items-center u-gap-30 u-wrap-wrap">
      <FormError error={uploadError} />
      <label htmlFor={`${inputPrefix}-category-${c.id}`} className="u-fs-80">
        Document category<span className="sr-only"> for {c.business_name}</span>
      </label>
      <select
        id={`${inputPrefix}-category-${c.id}`}
        value={docCategory}
        onChange={(e) => setDocCategory(e.target.value)}
        className="u-w-auto u-minh-24px u-p-p2rem-p45rem u-fs-80"
      >
        <option value="Certificate of Insurance">Certificate of Insurance</option>
        <option value="State License">State License</option>
        <option value="Surety Bond">Surety Bond</option>
        <option value="W-9 / Application">W-9 / Application</option>
        <option value="Other">Other</option>
      </select>
      <input
        id={`${inputPrefix}-${c.id}`}
        type="file"
        hidden
        onChange={async (e) => {
          const file = e.target.files?.[0];
          if (!file) return;
          setUploadError(null);
          const fd = new FormData();
          fd.append('file', file);
          fd.append('doc_category', docCategory);
          fd.append('supersede_existing', 'true');
          try {
            await api(`/api/permits/contractors/${c.id}/documents`, { method: 'POST', body: fd });
            showToast(`${docCategory} uploaded`, 'ok');
            await load();
          } catch (err) {
            setUploadError(err);
          } finally {
            e.target.value = '';
          }
        }}
      />
      <button
        type="button"
        className="btn sm u-p-p15rem-p45rem u-fs-75"
        aria-label={`+ Upload / Replace Doc for ${c.business_name}`}
        onClick={() => document.getElementById(`${inputPrefix}-${c.id}`)?.click()}
      >
        + Upload / Replace Doc
      </button>
    </div>
  );
}

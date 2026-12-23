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

import React, { useRef, useState } from 'react';
import { formatSize } from '../../../core/api.js';

export default function SupportingDocuments({ queuedDocs, setQueuedDocs }) {
  const [docCategory, setDocCategory] = useState('Certificate of Insurance');
  const [dropActive, setDropActive] = useState(false);
  const fileRef = useRef(null);

  const addFiles = (files) => {
    const list = Array.from(files || []);
    if (!list.length) return;
    setQueuedDocs(prev => [...prev, ...list.map(file => ({ file, category: docCategory }))]);
  };

  return (
    <div className="field" style={{ marginBottom: '.9rem' }}>
      <span style={{ fontWeight: 600, fontSize: '.86rem' }}>Upload Supporting Documents (COI, Design Plans, Survey)</span>
      <div className="row" style={{ marginBottom: '.4rem', alignItems: 'center' }}>
        <select aria-label="Document category" value={docCategory} onChange={(e) => setDocCategory(e.target.value)} style={{ width: 'auto' }}>
          <option value="Certificate of Insurance">Certificate of Insurance</option>
          <option value="Design Plans">Design Plans</option>
          <option value="Land Survey / Photos">Land Survey / Photos</option>
          <option value="Other">Other</option>
        </select>
        <button type="button" className="btn sm" onClick={() => fileRef.current?.click()}>Select Files</button>
        <input
          ref={fileRef}
          type="file"
          multiple
          hidden
          onChange={(e) => { addFiles(e.target.files); e.target.value = ''; }}
        />
      </div>
      <div
        className={`drop-zone${dropActive ? ' file-drag-over' : ''}`}
        onDragOver={(e) => { e.preventDefault(); setDropActive(true); }}
        onDragLeave={() => setDropActive(false)}
        onDrop={(e) => { e.preventDefault(); setDropActive(false); addFiles(e.dataTransfer?.files); }}
      >
        Drag &amp; drop supporting documents here (tagged as &ldquo;{docCategory}&rdquo;)
      </div>
      {queuedDocs.length > 0 && (
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '.4rem', marginTop: '.45rem' }}>
          {queuedDocs.map((q, idx) => (
            <span key={`${q.file.name}-${idx}`} className="badge neutral" style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem' }}>
              <span>[{q.category}] {q.file.name} ({formatSize(q.file.size)})</span>
              <button
                type="button"
                aria-label={`Remove ${q.file.name}`}
                style={{ border: 0, background: 'transparent', cursor: 'pointer', fontWeight: 700, minWidth: 24, minHeight: 24, display: 'inline-flex', alignItems: 'center', justifyContent: 'center', padding: 0, lineHeight: 1 }}
                onClick={() => setQueuedDocs(prev => prev.filter((_, i) => i !== idx))}
              >
                &times;
              </button>
            </span>
          ))}
        </div>
      )}
    </div>
  );
}

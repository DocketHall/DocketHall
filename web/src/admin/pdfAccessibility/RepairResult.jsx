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

function List({ title, lines }) {
  return (
    <>
      <strong>{title}</strong>
      <ul style={{ margin: '.2rem 0 .5rem 1.2rem' }}>{lines.map((line) => <li key={line}>{line}</li>)}</ul>
    </>
  );
}

/** What the last fix changed and what is still wrong. It stays until dismissed. */
export default function RepairResult({ repairResult, setRepairResult }) {
  const left = repairResult?.remaining_problems || [];
  return (
    <div role="status">
      {repairResult && (
        <div style={{ padding: '.7rem .85rem', marginBottom: '.75rem', border: '1px solid var(--cd-slate-200)', borderRadius: '8px', fontSize: '.86rem' }}>
          <h3 style={{ margin: '0 0 .4rem', fontSize: '.95rem' }}>
            {repairResult.changed ? 'Fixed what could be fixed' : 'Nothing was changed'}: {repairResult.title}
          </h3>
          {repairResult.changed
            ? <List title="What changed" lines={repairResult.actions_taken || []} />
            : <p>The file already has a title, and no page needed text recognition. It was not saved again.</p>}
          {repairResult.web_version_withdrawn && <p>The web version is offline. Open it, save it for the new file, and approve it again.</p>}
          {repairResult.exemption_revoked && <p>The exemption was removed, because the file changed.</p>}
          {left.length > 0
            ? <List title="Still wrong" lines={left} />
            : <p>Automatic checks find no more problems. A person must still review the file.</p>}
          {repairResult.changed && <p>The original file was kept.</p>}
          <button type="button" className="btn sm" onClick={() => setRepairResult(null)}>Dismiss</button>
        </div>
      )}
    </div>
  );
}

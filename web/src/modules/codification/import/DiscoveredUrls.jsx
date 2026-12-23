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
import BusyButton from '../../../core/BusyButton.jsx';

function DiscoveredToolbar({ urls, importBusy }) {
  const { discoveredUrls, discoverPageTitle, urlFilter, setUrlFilter, selectedUrls, setSelectedUrls, runBatchedUrlImport } = urls;
  return (
    <div className="between" style={{ marginBottom: '.5rem', gap: '.5rem', flexWrap: 'wrap' }}>
      <div>
        <strong>{discoveredUrls.length} PDF Link(s) Discovered</strong>
        {discoverPageTitle && <span className="muted" style={{ fontSize: '.82rem', marginLeft: 8 }}>({discoverPageTitle})</span>}
      </div>
      <div className="actions">
        <input
          type="search"
          aria-label="Filter discovered URLs"
          placeholder="Filter PDFs…"
          style={{ width: '160px', padding: '.25rem .45rem', fontSize: '.82rem' }}
          value={urlFilter}
          onChange={(e) => setUrlFilter(e.target.value)}
        />
        <button type="button" className="btn sm" onClick={() => setSelectedUrls(new Set(discoveredUrls.map((i) => i.url)))}>
          Select All
        </button>
        <button type="button" className="btn sm" onClick={() => setSelectedUrls(new Set())}>
          None
        </button>
        <BusyButton type="button" className="btn sm" busy={importBusy || !selectedUrls.size} onClick={() => runBatchedUrlImport(false)}>
          Analyze Selected ({selectedUrls.size})
        </BusyButton>
        <BusyButton type="button" className="btn sm primary" busy={importBusy || !selectedUrls.size} onClick={() => runBatchedUrlImport(true)}>
          Import &amp; Codify Selected ({selectedUrls.size})
        </BusyButton>
      </div>
    </div>
  );
}

function DiscoveredTable({ urls }) {
  const { filteredUrls, selectedUrls, setSelectedUrls } = urls;
  return (
    <div role="region" tabIndex={0} aria-label="City Code import preview" style={{ maxHeight: 260, overflowY: 'auto', overflowX: 'auto', background: 'var(--cd-white)', border: '1px solid var(--cd-slate-200)', borderRadius: 6 }}>
      <table aria-label="City Code import preview">
        <thead>
          <tr><th scope="col" style={{ width: 32 }}><span className="sr-only">Select</span></th><th scope="col">Ch.</th><th scope="col">Sec.</th><th scope="col">Title / Link Label</th><th scope="col">Filename</th></tr>
        </thead>
        <tbody>
          {filteredUrls.map((it) => (
            <tr key={it.url}>
              <td>
                <input aria-label="Select city code import option"
                  type="checkbox"
                  style={{ width: 'auto' }}
                  checked={selectedUrls.has(it.url)}
                  onChange={() => {
                    setSelectedUrls((prev) => {
                      const next = new Set(prev);
                      if (next.has(it.url)) next.delete(it.url);
                      else next.add(it.url);
                      return next;
                    });
                  }}
                />
              </td>
              <td><span className="badge active">{it.chapter_prefix}</span></td>
              <td><strong>{it.section_number || '—'}</strong></td>
              <td>{it.title || it.link_text || '—'}</td>
              <td className="muted" style={{ fontSize: '.78rem' }}>{it.filename}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function DiscoveredUrls({ urls, importBusy }) {
  if (!urls.discoveredUrls.length) return null;
  return (
    <div style={{ border: '1px solid var(--cd-slate-300)', borderRadius: 8, padding: '.75rem', background: 'var(--cd-slate-50)', marginBottom: '.75rem' }}>
      <DiscoveredToolbar urls={urls} importBusy={importBusy} />
      <DiscoveredTable urls={urls} />
    </div>
  );
}

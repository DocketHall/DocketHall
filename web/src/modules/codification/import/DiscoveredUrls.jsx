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
    <div className="between u-mb-50 u-gap-50 u-wrap-wrap">
      <div>
        <strong>{discoveredUrls.length} PDF Link(s) Discovered</strong>
        {discoverPageTitle && <span className="muted u-fs-80 u-ml-8px">({discoverPageTitle})</span>}
      </div>
      <div className="actions">
        <input
          type="search"
          aria-label="Filter discovered URLs"
          placeholder="Filter PDFs…"
          className="u-w-160px u-p-p25rem-p45rem u-fs-80"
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
    <div role="region" tabIndex={0} aria-label="City Code import preview" className="u-maxh-260px u-overflow-y-auto u-scroll-x u-bg-white u-border-1px-solid-slate-200 u-radius-6px">
      <table aria-label="City Code import preview">
        <thead>
          <tr><th scope="col" className="u-w-32px"><span className="sr-only">Select</span></th><th scope="col">Ch.</th><th scope="col">Sec.</th><th scope="col">Title / Link Label</th><th scope="col">Filename</th></tr>
        </thead>
        <tbody>
          {filteredUrls.map((it) => (
            <tr key={it.url}>
              <td>
                <input aria-label="Select city code import option"
                  type="checkbox"
                  className="u-w-auto"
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
              <td className="muted u-fs-80">{it.filename}</td>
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
    <div className="u-border-1px-solid-slate-300 u-radius-8px u-p-75 u-bg-slate-50 u-mb-75">
      <DiscoveredToolbar urls={urls} importBusy={importBusy} />
      <DiscoveredTable urls={urls} />
    </div>
  );
}

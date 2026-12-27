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
import Tag from '../../../core/Tag.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import type { UrlImport } from './useUrlImport.js';
import { counted } from '../../../core/words.js';
import { SEARCH_LENGTH } from '../../../core/searchWords.js';

function DiscoveredToolbar({ urls, importBusy }: { urls: UrlImport; importBusy: boolean }) {
  const { discoveredUrls, discoverPageTitle, urlFilter, setUrlFilter, selectedUrls, setSelectedUrls, runBatchedUrlImport } = urls;
  return (
    <div className="between wraps-row">
      <div>
        <strong>{counted(discoveredUrls.length, 'PDF Link')} Discovered</strong>
        {discoverPageTitle && <span className="muted small-text gap-left">({discoverPageTitle})</span>}
      </div>
      <div className="actions">
        <input
          maxLength={SEARCH_LENGTH}
          type="search"
          aria-label="Filter discovered URLs"
          placeholder="Filter PDFs…"
          className="input-sm"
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

function DiscoveredTable({ urls }: { urls: UrlImport }) {
  const { filteredUrls, selectedUrls, setSelectedUrls } = urls;
  return (
    <div role="region" tabIndex={0} aria-label="City Code import preview" className="scroll-y scroll-x panel">
      <table aria-label="City Code import preview">
        <thead>
          <tr><th scope="col" className="input-xs"><span className="sr-only">Select</span></th><th scope="col">Ch.</th><th scope="col">Sec.</th><th scope="col">Title / Link Label</th><th scope="col">Filename</th></tr>
        </thead>
        <tbody>
          {filteredUrls.map((it) => (
            <tr key={it.url}>
              <td>
                <input aria-label="Select city code import option"
                  type="checkbox"
                  className="fit-width"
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
              <td><Tag tone="ok">{it.chapter_prefix}</Tag></td>
              <td><strong>{it.section_number || '—'}</strong></td>
              <td>{it.title || it.link_text || '—'}</td>
              <td className="muted small-text">{it.filename}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function DiscoveredUrls({ urls, importBusy }: { urls: UrlImport; importBusy: boolean }) {
  if (!urls.discoveredUrls.length) return null;
  return (
    <div className="surface box-pad gap-below">
      <DiscoveredToolbar urls={urls} importBusy={importBusy} />
      <DiscoveredTable urls={urls} />
    </div>
  );
}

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
import ImportProblems from '../ImportProblems.jsx';
import DiscoveredUrls from './DiscoveredUrls.jsx';
import type { UrlImport } from './useUrlImport.js';

export default function UrlCrawlTab({ urls, importBusy }: { urls: UrlImport; importBusy: boolean }) {
  const { crawlPageUrl, setCrawlPageUrl, crawlUrlsText, setCrawlUrlsText, discoverWarnings, runDiscoverUrls } = urls;
  return (
    <div>
      <div className="row row-end">
        <div className="field field-main">
          <label htmlFor="crawl-page-url">Existing City Code Webpage URL</label>
          <input
            id="crawl-page-url"
            type="url"
            placeholder="https://www.cityofexample.gov/city-code/"
            value={crawlPageUrl}
            onChange={(e) => setCrawlPageUrl(e.target.value)}
          />
        </div>
        <BusyButton
          type="button"
          className="btn sm primary"
          busy={importBusy || !crawlPageUrl.trim()}
          onClick={() => runDiscoverUrls('page')}
        >
          Scan Webpage for PDFs
        </BusyButton>
      </div>

      <details className="gap-below">
        <summary className="text-accent disclosure">
          Or paste a list of direct PDF URLs (one per line)
        </summary>
        <div className="gap-above-sm">
          <textarea id="crawl-urls-text" aria-label="Crawl Urls Text"
            rows={4}
            placeholder={'https://example.gov/code/Section-101.pdf\nhttps://example.gov/code/Section-102.pdf'}
            value={crawlUrlsText}
            onChange={(e) => setCrawlUrlsText(e.target.value)}
          />
          <div className="gap-above-sm flush-bottom">
            <BusyButton
              type="button"
              className="btn sm"
              busy={importBusy || !crawlUrlsText.trim()}
              onClick={() => runDiscoverUrls('list')}
            >
              Load URL List
            </BusyButton>
          </div>
        </div>
      </details>

      <ImportProblems warnings={discoverWarnings} />

      <DiscoveredUrls urls={urls} importBusy={importBusy} />
    </div>
  );
}

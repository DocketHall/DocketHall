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

export default function ExternalUrlsField({ externalUrls, setExternalUrls }) {
  return (
    <div className="field">
      <div className="u-display-flex u-justify-space-between u-items-center u-mb-35">
        <label className="u-m-0">External Websites for AI Search (optional)</label>
        <button
          type="button"
          className="btn sm"
          onClick={() => setExternalUrls((prev) => [...prev, ''])}
        >
          + Add Website
        </button>
      </div>
      <div className="muted u-fs-80 u-mb-45">
        Allow the AI assistant (staff and public portal) to search external municipal websites when information isn&apos;t in DocketHall.
      </div>
      {externalUrls.map((url, idx) => (
        <div key={idx} className="u-display-flex u-gap-50 u-mb-40">
          <label className="labelled-field">
            <span>External website URL</span>
            <input aria-label={`External website URL ${idx + 1}`}
              type="url"
              placeholder="https://example.gov/"
              value={url}
              onChange={(e) => {
                const next = [...externalUrls];
                next[idx] = e.target.value;
                setExternalUrls(next);
              }}
            />
          </label>
          <button
            type="button"
            className="btn sm"
            aria-label={`Remove external URL ${url || idx + 1}`}
            onClick={() => setExternalUrls((prev) => prev.filter((_, i) => i !== idx))}
          >
            Remove
          </button>
        </div>
      ))}
    </div>
  );
}

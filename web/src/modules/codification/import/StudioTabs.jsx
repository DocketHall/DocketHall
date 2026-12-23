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
import { handleTabListKeyDown } from '../../../core/a11y.js';

export default function StudioTabs({ studioTab, setStudioTab }) {
  return (
    <div className="code-import-tabs" role="tablist" aria-label="Bulk import methods" onKeyDown={handleTabListKeyDown}>
      <button
        type="button"
        role="tab"
        aria-selected={studioTab === 'upload'}
        tabIndex={studioTab === 'upload' ? 0 : -1}
        className={`btn sm${studioTab === 'upload' ? ' primary' : ''}`}
        onClick={() => setStudioTab('upload')}
      >
        Upload PDFs / Folder / .zip
      </button>
      <button
        type="button"
        role="tab"
        aria-selected={studioTab === 'urls'}
        tabIndex={studioTab === 'urls' ? 0 : -1}
        className={`btn sm${studioTab === 'urls' ? ' primary' : ''}`}
        onClick={() => setStudioTab('urls')}
      >
        Crawl Website / Bulk URLs
      </button>
      <button
        type="button"
        role="tab"
        aria-selected={studioTab === 'sync'}
        tabIndex={studioTab === 'sync' ? 0 : -1}
        className={`btn sm${studioTab === 'sync' ? ' primary' : ''}`}
        onClick={() => setStudioTab('sync')}
      >
        Sync Existing Linked PDFs
      </button>
    </div>
  );
}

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


import React, { useState } from 'react';
import { useToast } from '../../core/toast.jsx';
import FormError from '../../core/FormError.jsx';
import { useUnsavedChanges } from '../../core/unsavedChanges.js';
import { useTab } from '../../core/address.js';
import ImportOptions from './import/ImportOptions.jsx';
import ImportPreviewPanel from './import/ImportPreviewPanel.jsx';
import ImportProgress from './import/ImportProgress.jsx';
import ImportResults from './import/ImportResults.jsx';
import LinkedSyncTab from './import/LinkedSyncTab.jsx';
import StudioTabs from './import/StudioTabs.jsx';
import UploadTab from './import/UploadTab.jsx';
import UrlCrawlTab from './import/UrlCrawlTab.jsx';
import { useCommitPreview } from './import/useCommitPreview.js';
import { DEFAULT_SETTINGS } from './import/importSettings.js';
import { useImportRun } from './import/useImportRun.js';
import { useLinkedSync } from './import/useLinkedSync.js';
import { usePdfImport } from './import/usePdfImport.js';
import { usePreviewEditing } from './import/usePreviewEditing.js';
import { useUrlDiscovery } from './import/useUrlDiscovery.js';
import { useUrlImport } from './import/useUrlImport.js';
import type { UserPayload } from '../../core/types.js';
import type { CodeChapter } from './types.js';

const STUDIO_TABS = ['upload', 'urls', 'sync'];
interface CodificationImportStudioProps {
  me?: UserPayload | null;
  chapters: CodeChapter[];
}

export default function CodificationImportStudio({ me, chapters }: CodificationImportStudioProps) {
  const showToast = useToast();
  const [studioTab, setStudioTab] = useTab('codification-admin/import', STUDIO_TABS);
  // The tabs unmount when switched, so what they hold is kept here
  const run = useImportRun();
  const [settings, setSettings] = useState(DEFAULT_SETTINGS);
  const upload = usePdfImport({ run, settings, showToast });
  const urls = useUrlDiscovery({ perform: run.perform, showToast });
  const importUrls = useUrlImport({ run, settings, showToast });
  const sync = useLinkedSync({ chapters, run, settings, showToast });
  useUnsavedChanges(Boolean(
    upload.files.length || run.preview || (urls.typed.urls_text.trim() && !urls.found.items.length),
  ), { within: '/app/codification-admin/import' });
  const editing = usePreviewEditing(run.setPreview);
  const commitEditedPreview = useCommitPreview({ run, settings, onUploadsSaved: () => upload.setFiles([]), showToast });

  return (
      <div className="card">
        <h2 className="flush-top">Bulk Import &amp; Codify Studio</h2>

        <StudioTabs studioTab={studioTab} setStudioTab={setStudioTab} />

        <ImportOptions me={me} chapters={chapters} studioTab={studioTab} settings={settings} onChange={setSettings} />

        <FormError error={run.error} fields={{ page_url: 'crawl-page-url', urls_text: 'crawl-urls-text' }} />

        {/* TAB 1: DRAG-AND-DROP FOLDER / ZIP / PDFs */}
        {studioTab === 'upload' && <UploadTab upload={upload} importBusy={run.busy} onClear={() => { upload.setFiles([]); run.setPreview(null); }} />}

        {/* TAB 2: WEBSITE CRAWLER & BULK URL IMPORT */}
        {studioTab === 'urls' && <UrlCrawlTab urls={urls} importBusy={run.busy} onImport={importUrls} />}

        {/* TAB 3: SYNC EXISTING LINKED PDFS */}
        {studioTab === 'sync' && <LinkedSyncTab sync={sync} importBusy={run.busy} chapters={chapters} />}

        <ImportProgress progress={run.progress} />

        {run.preview && (
          <ImportPreviewPanel
            tree={run.preview.tree}
            busy={run.busy}
            editing={editing}
            oneChapter={Boolean(settings.target_chapter_id)}
            onCommit={commitEditedPreview}
            onDismiss={() => run.setPreview(null)}
          />
        )}

        <ImportResults importSummary={run.summary} bulkResult={sync.bulkResult} />
      </div>
  );
}

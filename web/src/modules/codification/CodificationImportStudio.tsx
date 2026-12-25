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
import { useToast } from '../../core/toast.jsx';
import FormError from '../../core/FormError.jsx';
import { useUnsavedChanges } from '../../core/unsavedChanges.js';
import { useUrlTab } from '../../core/useUrlTab.js';
import ImportOptions from './import/ImportOptions.jsx';
import ImportPreviewPanel from './import/ImportPreviewPanel.jsx';
import ImportProgress from './import/ImportProgress.jsx';
import ImportResults from './import/ImportResults.jsx';
import LinkedSyncTab from './import/LinkedSyncTab.jsx';
import StudioTabs from './import/StudioTabs.jsx';
import UploadTab from './import/UploadTab.jsx';
import UrlCrawlTab from './import/UrlCrawlTab.jsx';
import { useCommitPreview } from './import/useCommitPreview.js';
import { useImportOptions } from './import/useImportOptions.js';
import { useImportRun } from './import/useImportRun.js';
import { useLinkedSync } from './import/useLinkedSync.js';
import { usePdfImport } from './import/usePdfImport.js';
import { usePreviewEditing } from './import/usePreviewEditing.js';
import { useUrlImport } from './import/useUrlImport.js';
import type { UserPayload } from '../../core/types.js';
import type { CodeChapter } from './types.js';

const STUDIO_TABS = ['upload', 'urls', 'sync'];
interface CodificationImportStudioProps {
  me?: UserPayload | null;
  chapters: CodeChapter[];
  onRefresh: () => unknown;
}

export default function CodificationImportStudio({ me, chapters, onRefresh }: CodificationImportStudioProps) {
  const showToast = useToast();
  const [studioTab, setStudioTab] = useUrlTab('codification-admin/import', STUDIO_TABS, 'upload');
  // The tabs unmount when switched, so what they hold is kept here
  const run = useImportRun();
  const options = useImportOptions();
  const upload = usePdfImport({ run, options, showToast, onRefresh });
  const urls = useUrlImport({ run, options, showToast, onRefresh });
  const sync = useLinkedSync({ chapters, run, options, showToast, onRefresh });
  useUnsavedChanges(Boolean(
    upload.importFiles.length || run.importPreview || (urls.crawlUrlsText.trim() && !urls.discoveredUrls.length),
  ), { within: '/app/codification-admin/import' });
  const editing = usePreviewEditing(run.setImportPreview);
  const commitEditedPreview = useCommitPreview({ run, options, setImportFiles: upload.setImportFiles, showToast, onRefresh });

  return (
      <div className="card" data-no-unsaved>
        <h2 className="flush-top">Bulk Import &amp; Codify Studio</h2>

        <StudioTabs studioTab={studioTab} setStudioTab={setStudioTab} />

        <ImportOptions me={me} chapters={chapters} studioTab={studioTab} options={options} />

        <FormError error={run.importError} fields={{ page_url: 'crawl-page-url', urls_text: 'crawl-urls-text' }} />

        {/* TAB 1: DRAG-AND-DROP FOLDER / ZIP / PDFs */}
        {studioTab === 'upload' && <UploadTab upload={upload} run={run} />}

        {/* TAB 2: WEBSITE CRAWLER & BULK URL IMPORT */}
        {studioTab === 'urls' && <UrlCrawlTab urls={urls} importBusy={run.importBusy} />}

        {/* TAB 3: SYNC EXISTING LINKED PDFS */}
        {studioTab === 'sync' && <LinkedSyncTab sync={sync} importBusy={run.importBusy} chapters={chapters} />}

        <ImportProgress progressInfo={run.progressInfo} />

        <ImportPreviewPanel run={run} editing={editing} oneChapter={Boolean(options.importTargetChapId)} onCommit={commitEditedPreview} />

        <ImportResults importSummary={run.importSummary} bulkResult={sync.bulkResult} />
      </div>
  );
}

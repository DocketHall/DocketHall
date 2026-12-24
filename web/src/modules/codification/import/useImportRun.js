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


import { useState } from 'react';

/** What an import is doing and what it has produced, shared by every import method. */
export function useImportRun() {
  const [importPreview, setImportPreview] = useState(null);
  // The uploads behind the preview, one entry per batch; null when the preview came from URLs
  const [previewBatches, setPreviewBatches] = useState(null);
  const [importBusy, setImportBusy] = useState(false);
  const [progressInfo, setProgressInfo] = useState(null); // { label, done, total }
  const [importSummary, setImportSummary] = useState(null);
  const [importError, setImportError] = useState(null);
  return {
    importPreview,
    setImportPreview,
    previewBatches,
    setPreviewBatches,
    importBusy,
    setImportBusy,
    progressInfo,
    setProgressInfo,
    importSummary,
    setImportSummary,
    importError,
    setImportError,
  };
}

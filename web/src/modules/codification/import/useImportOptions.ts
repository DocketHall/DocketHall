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

export type ImportSettings = ReturnType<typeof useImportOptions>;

/** The parsing and publishing options, and the upload request they make. */
export function useImportOptions() {
  const [importTargetChapId, setImportTargetChapId] = useState('');
  const [importOverwrite, setImportOverwrite] = useState(false);
  const [importSplitChildren, setImportSplitChildren] = useState(true);
  const [importEnableOcr, setImportEnableOcr] = useState(true);
  const [importPublishImmediately, setImportPublishImmediately] = useState(false);
  const [failingPdfsReason, setFailingPdfsReason] = useState('');

  const uploadForm = (files: File[], commit: boolean) => {
    const fd = new FormData();
    for (const f of files) fd.append('files', f);
    fd.append('commit', String(commit));
    fd.append('overwrite_existing', String(importOverwrite));
    fd.append('split_children', String(importSplitChildren));
    fd.append('enable_ocr', String(importEnableOcr));
    fd.append('publish_immediately', String(importPublishImmediately));
    if (importTargetChapId) fd.append('target_chapter_id', importTargetChapId);
    if (failingPdfsReason.trim()) fd.append('failing_pdfs_reason', failingPdfsReason.trim());
    return fd;
  };

  return {
    importTargetChapId,
    setImportTargetChapId,
    importOverwrite,
    setImportOverwrite,
    importSplitChildren,
    setImportSplitChildren,
    importEnableOcr,
    setImportEnableOcr,
    importPublishImmediately,
    setImportPublishImmediately,
    failingPdfsReason,
    setFailingPdfsReason,
    uploadForm,
  };
}

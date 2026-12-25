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


import React, { useEffect, useRef, useState } from 'react';
import { useToast } from '../../core/toast.jsx';
import { useUnsavedChanges } from '../../core/unsavedChanges.js';
import { usePdfUpload } from '../../core/usePdfUpload.js';
import CodifiedText from './editor/CodifiedText.jsx';
import ImageDialog from './editor/ImageDialog.jsx';
import RevisionHistory from './editor/RevisionHistory.jsx';
import SaveArea from './editor/SaveArea.jsx';
import SaveButtons from './editor/SaveButtons.jsx';
import SectionFields from './editor/SectionFields.jsx';
import SectionTitleBar from './editor/SectionTitleBar.jsx';
import { useImageInsert } from './editor/useImageInsert.js';
import { useRevisions } from './editor/useRevisions.js';
import { useSaveStatus } from './editor/useSaveStatus.js';
import { useSectionFields } from './editor/useSectionFields.js';
import { useSectionPdf } from './editor/useSectionPdf.js';
import { useSectionSave } from './editor/useSectionSave.js';
import type { UserPayload } from '../../core/types.js';
import type { TreeSection } from './types.js';

export { PreviewTreeNode } from './editor/PreviewTreeNode.jsx';

interface SectionEditorProps {
  section: TreeSection;
  me?: UserPayload | null;
  allSectionsMap?: Map<string, TreeSection>;
  onBack?: () => void;
  onSaved?: () => unknown;
  onReload?: () => unknown;
}

/** Edits one section. To load another section, or a newer copy of this one, remount it with a new `key`. */
export function SectionEditor({ section, me, allSectionsMap, onBack, onSaved, onReload }: SectionEditorProps) {
  const form = useSectionFields(section);
  const status = useSaveStatus();
  // Reading a PDF, cleaning up the text and inserting an image all change it without typing.
  useUnsavedChanges(form.dirty || Boolean(status.changeSummary.trim()));
  const [previewMode, setPreviewMode] = useState(false);
  const taRef = useRef<HTMLTextAreaElement>(null);
  const headingRef = useRef<HTMLHeadingElement>(null);
  const showToast = useToast();
  const { uploadFile, overrideDialog } = usePdfUpload(me);

  useEffect(() => {
    headingRef.current?.focus();
  }, []);

  const { body, setBody } = form;
  const image = useImageInsert({ sectionId: section.id, body, setBody, taRef, showToast });
  const { revisions, revisionsErr, loadRevisions } = useRevisions(section.id);
  const { refreshAfterSave, handleSave, reloadSection, handleSplit, handleReformat } = useSectionSave(
    { section, form, status, loadRevisions, onSaved, onReload, showToast },
  );
  const { handleExtract, handlePdfUpload } = useSectionPdf({ section, form, status, uploadFile, refreshAfterSave, showToast });

  const openImageDialog = () => {
    image.setImgErr('');
    setPreviewMode(false);
    image.setImgModalOpen(true);
  };

  return (
    <section id="section-codification-admin">
      <SectionTitleBar section={section} saved={form.saved} headingRef={headingRef} onBack={onBack} />

      <div className="card">
        <form data-no-unsaved onSubmit={handleSave}>
          <SectionFields form={form} />

          <CodifiedText
            section={section}
            allSectionsMap={allSectionsMap}
            form={form}
            busy={status.busy}
            previewMode={previewMode}
            setPreviewMode={setPreviewMode}
            taRef={taRef}
            onInsertImage={openImageDialog}
            onReformat={handleReformat}
            onSplit={handleSplit}
          />

          <ImageDialog image={image} />

          <SaveArea form={form} status={status} onReload={onReload} reloadSection={reloadSection} />

          <SaveButtons sectionId={section.id} busy={status.busy} onExtract={handleExtract} onPdfUpload={handlePdfUpload} />
        </form>
      </div>

      <RevisionHistory revisions={revisions} revisionsErr={revisionsErr} loadRevisions={loadRevisions} />
      {overrideDialog}
    </section>
  );
}

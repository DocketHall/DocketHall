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
import { api } from '../../core/api.js';
import Form from '../../core/Form.jsx';
import { NOT_SENT, useAppForm } from '../../core/form.js';
import { changedFields } from '../../core/formFields.js';
import { refresh } from '../../core/loaded.js';
import { useToast } from '../../core/toast.jsx';
import { useUnsavedChanges } from '../../core/unsavedChanges.js';
import CodifiedText from './editor/CodifiedText.jsx';
import RevisionHistory from './editor/RevisionHistory.jsx';
import SaveArea from './editor/SaveArea.jsx';
import SaveButtons from './editor/SaveButtons.jsx';
import SectionFields from './editor/SectionFields.jsx';
import SectionTitleBar from './editor/SectionTitleBar.jsx';
import { fieldsToSave, savedFields } from './editor/sectionValues.js';
import { useSectionTools } from './editor/useSectionTools.js';
import type { SavedCodeSectionOut } from '../../core/apiTypes/index.js';
import type { TreeSection } from './types.js';

export { PreviewTreeNode } from './editor/PreviewTreeNode.jsx';

interface SectionEditorProps {
  section: TreeSection;
  allSectionsMap?: Map<string, TreeSection>;
  onBack?: () => void;
}

/** Edits one section. To load another section, or a newer copy of this one, remount it with a new `key`. */
export function SectionEditor({ section, allSectionsMap, onBack }: SectionEditorProps) {
  // The copy on the server as this editor last saw it. Splitting and reading a PDF change it too.
  const [saved, setSaved] = useState(() => savedFields(section));
  // Said about one save, and no part of the section.
  const [changeSummary, setChangeSummary] = useState('');
  const [emailSubscribers, setEmailSubscribers] = useState(true);
  const [notices, setNotices] = useState<string[]>([]);
  const [warnings, setWarnings] = useState<string[]>([]);
  const headingRef = useRef<HTMLHeadingElement>(null);
  const showToast = useToast();
  useUnsavedChanges(Boolean(changeSummary.trim()), { discard: () => setChangeSummary('') });

  useEffect(() => {
    headingRef.current?.focus();
  }, []);

  const form = useAppForm({
    values: saved,
    send: async (values) => {
      const next = fieldsToSave(values);
      const summary = changeSummary.trim();
      const changes = { ...changedFields(next, saved), ...(summary && { change_summary: summary }) };
      if (!Object.keys(changes).length) {
        showToast('No changes to save', 'ok');
        return NOT_SENT;
      }
      return api<SavedCodeSectionOut>(`/api/codification/sections/${section.id}`, {
        method: 'PATCH',
        body: JSON.stringify(next.is_published && !emailSubscribers ? { ...changes, notify_subscribers: false } : changes),
        opened: saved,
      });
    },
    done: async (res, values) => {
      const next = fieldsToSave(values);
      setSaved(next);
      setChangeSummary('');
      // Someone who saves again while correcting the text does not email everyone each time.
      if (res.subscribers_emailed) setEmailSubscribers(false);
      setNotices([]);
      setWarnings(res.warnings || []);
      showToast(`Saved Section ${next.section_number}`, 'ok');
      await refresh('/api/codification');
    },
  });
  const tools = useSectionTools({
    section,
    form,
    saved,
    onStored: (fields) => setSaved((was) => ({ ...was, ...fields })),
    suggestSummary: (text) => setChangeSummary((was) => (was.trim() ? was : text)),
    setNotices,
    showToast,
  });
  const busy = form.busy || tools.working;

  return (
    <section id="section-codification-admin">
      <SectionTitleBar sectionId={section.id} saved={saved} headingRef={headingRef} onBack={onBack} />

      <div className="card">
        <Form of={form}>
          <SectionFields register={form.register} />

          <CodifiedText
            section={section}
            allSectionsMap={allSectionsMap}
            form={form}
            busy={busy}
            onReformat={tools.reformat}
            onSplit={tools.split}
            showToast={showToast}
          />

          <SaveArea
            form={form}
            changeSummary={changeSummary}
            setChangeSummary={setChangeSummary}
            emailSubscribers={emailSubscribers}
            setEmailSubscribers={setEmailSubscribers}
            notices={notices}
            warnings={warnings}
          />

          <SaveButtons sectionId={section.id} busy={busy} onExtract={tools.readPdf} onPdfUpload={tools.attachPdf} />
        </Form>
      </div>

      <RevisionHistory sectionId={section.id} />
    </section>
  );
}

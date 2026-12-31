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
import type { RefObject } from 'react';
import { api } from '../../../core/api.js';
import BusyButton from '../../../core/BusyButton.jsx';
import Field from '../../../core/Field.jsx';
import Form from '../../../core/Form.jsx';
import { useAppForm } from '../../../core/form.js';
import { changedFields } from '../../../core/formFields.js';
import { refresh } from '../../../core/loaded.js';
import WordOptions from '../../../core/WordOptions.jsx';
import type { DocTemplateOut } from '../../../core/apiTypes/index.js';
import type { DocumentTemplate } from '../types.js';

/** Shows what was done, or nothing. */
type Say = (message: string) => void;

interface EditTemplateFormProps {
  template: DocumentTemplate;
  headingRef: RefObject<HTMLHeadingElement | null>;
  onSay: Say;
  onClose: () => void;
}

export function EditTemplateForm({ template, headingRef, onSay, onClose }: EditTemplateFormProps) {
  const form = useAppForm({
    values: { name: template.name, doc_kind: String(template.doc_kind), body_template: template.body_template },
    record: template.id,
    send: (values, { opened }) => {
      onSay('');
      return api<DocTemplateOut>(`/api/agendas/doc-templates/${template.id}`, {
        method: 'PATCH', body: JSON.stringify(changedFields(values, opened)), opened,
      });
    },
    done: (_, { name }) => {
      onClose();
      onSay(`Saved "${name}".`);
      return refresh('/api/agendas');
    },
  });
  return (
    <Form of={form}>
      <h3 ref={headingRef} tabIndex={-1} className="block-title">Edit {template.name}</h3>
      <div className="row gap-below">
        <Field label="Name" className="field-main" required>
          <input id="agendaprefspage-name" {...form.register('name')} />
        </Field>
        <div className="field field-sm">
          <label htmlFor="agendaprefspage-kind">Kind</label>
          <select id="agendaprefspage-kind" {...form.register('doc_kind')}>
            <WordOptions kind="agenda_document" />
          </select>
        </div>
      </div>
      <Field label="Template Body" className="gap-below" required>
        <textarea id="agendaprefspage-template-body" rows={6} {...form.register('body_template')} />
      </Field>
      <div className="actions">
        <BusyButton type="submit" className="btn sm primary" busy={form.busy}>{form.busy ? 'Saving…' : 'Save Template'}</BusyButton>
        <button type="button" className="btn sm" onClick={onClose}>Cancel</button>
      </div>
    </Form>
  );
}

export function NewTemplateForm({ onSay }: { onSay: Say }) {
  // The kind stays for the next one.
  const [kind, setKind] = useState('resolution');
  const form = useAppForm({
    values: { name: '', doc_kind: kind, body_template: '' },
    blankAfter: true,
    send: ({ name, ...rest }) => {
      onSay('');
      return api<DocTemplateOut>('/api/agendas/doc-templates', { method: 'POST', body: JSON.stringify({ name: name.trim(), ...rest }) });
    },
    done: (_, { doc_kind }) => {
      setKind(doc_kind);
      onSay('Created document template.');
      return refresh('/api/agendas');
    },
  });
  return (
    <Form of={form} className="gap-above-sm">
      <div className="row gap-below">
        <Field label="Template Name" className="field-main" required>
          <input id="agendaprefspage-template-name" placeholder="e.g. Budget Amendment Resolution" {...form.register('name')} />
        </Field>
        <div className="field field-sm">
          <label htmlFor="agendaprefspage-kind-2">Kind</label>
          <select id="agendaprefspage-kind-2" {...form.register('doc_kind')}>
            <WordOptions kind="agenda_document" />
          </select>
        </div>
      </div>
      <Field label="Template Body" className="gap-below" required>
        <textarea id="agendaprefspage-template-body-2" rows={5} placeholder="WHEREAS, ..." {...form.register('body_template')} />
      </Field>
      <BusyButton type="submit" className="btn sm primary" busy={form.busy}>{form.busy ? 'Creating…' : 'Create Template'}</BusyButton>
    </Form>
  );
}

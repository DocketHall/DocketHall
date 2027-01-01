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
import Tag from '../../../core/Tag.jsx';
import { confirmAction } from '../../../core/ConfirmDialog.jsx';
import { api } from '../../../core/api.js';
import { refresh } from '../../../core/loaded.js';
import RowActions from '../../../core/RowActions.jsx';
import type { ReactElement } from 'react';
import type { AdminView, CodeSection } from '../types.js';

interface SectionNumberCellProps {
  section: CodeSection;
  depth: number;
  isOpen: boolean;
  setExpandedAdminRows: AdminView['setExpandedAdminRows'];
}

function SectionNumberCell({ section: s, depth, isOpen, setExpandedAdminRows }: SectionNumberCellProps) {
  const children = s.children || [];
  const hasChildren = children.length > 0;
  return (
    <td style={{ paddingLeft: `${0.5 + depth * 1.25}rem` }}>
      {hasChildren ? (
        <button
          type="button"
          className="link-btn gap-right"
          aria-expanded={isOpen}
          aria-label={isOpen ? `Collapse ${s.section_number}` : `Expand ${s.section_number}`}
          onClick={() => setExpandedAdminRows((prev) => ({ ...prev, [s.id]: !isOpen }))}
        >
          <span aria-hidden="true">{isOpen ? '▾' : '▸'}</span>
        </button>
      ) : depth > 0 ? (
        <span className="muted gap-right" aria-hidden="true">↳</span>
      ) : null}
      <strong>{s.section_number}</strong>
      {hasChildren && <span className="muted small-text gap-left">({children.length})</span>}
    </td>
  );
}

function SectionRowActions({ section: s, openSection }: { section: CodeSection } & Pick<AdminView, 'openSection'>) {
  const hasChildren = (s.children || []).length > 0;
  return (
    <RowActions label={`More actions for section ${s.section_number}`}>
      <button
        type="button"
        className="btn sm primary"
        aria-label={`Edit / Codify section ${s.section_number}`}
        data-focus-key={`section-${s.id}`}
        onClick={() => openSection(s.id)}
      >
        Edit / Codify
      </button>
      <a className="btn sm" aria-label={`Open PDF for section ${s.section_number} (opens in new tab)`} href={`/api/codification/sections/${s.id}/pdf`} target="_blank" rel="noreferrer">PDF<span className="sr-only"> (opens in new tab)</span></a>
      <button
        type="button"
        className="btn sm danger"
        aria-label={`Delete section ${s.section_number}`}
        onClick={async () => {
          if (!(await confirmAction({ title: `Delete Section ${s.section_number}${hasChildren ? ' and its child sub-sections' : ''}?`, message: 'This cannot be undone.', confirmLabel: 'Delete', danger: true }))) return;
          await api(`/api/codification/sections/${s.id}`, { method: 'DELETE' });
          await refresh('/api/codification');
        }}
      >
        Delete
      </button>
    </RowActions>
  );
}

function SectionRow({ section: s, depth, isOpen, view }: { section: CodeSection; depth: number; isOpen: boolean; view: AdminView }) {
  const { selectedIds, toggleSelectId, setExpandedAdminRows, openSection } = view;
  return (
    <tr>
      <td className="input-xs">
        <input
          type="checkbox"
          className="fit-width"
          aria-label={`Select section ${s.section_number}`}
          checked={selectedIds.has(s.id)}
          onChange={() => toggleSelectId(s.id)}
        />
      </td>
      <SectionNumberCell section={s} depth={depth} isOpen={isOpen} setExpandedAdminRows={setExpandedAdminRows} />
      <td>{s.title}</td>
      <td><Tag tone={s.is_published ? 'ok' : 'warn'}>{s.is_published ? 'Published' : 'Draft'}</Tag></td>
      <td className="muted small-text">
        {s.has_uploaded_pdf ? 'Uploaded PDF' : (s.source_pdf_url ? 'External PDF' : (depth > 0 ? 'Sub-Section' : 'No PDF'))}
        {s.body ? ' · Has Text' : ''}
      </td>
      <td>
        <SectionRowActions section={s} openSection={openSection} />
      </td>
    </tr>
  );
}

/** The table rows for these sections and every open sub-section under them. */
export function renderAdminSectionRows(view: AdminView, sections: CodeSection[], depth = 0) {
  const rows: ReactElement[] = [];
  for (const s of sections || []) {
    const children = s.children || [];
    const isOpen = children.length > 0 && (Boolean(view.search.trim()) || !!view.expandedAdminRows[s.id]);
    rows.push(<SectionRow key={s.id} section={s} depth={depth} isOpen={isOpen} view={view} />);
    if (isOpen) {
      rows.push(...renderAdminSectionRows(view, children, depth + 1));
    }
  }
  return rows;
}

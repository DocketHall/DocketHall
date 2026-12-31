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
import { api, formatDate } from '../../../core/api.js';
import { InlineEditable } from '../../../core/InlineEditable.jsx';
import AgendaMoreActions from './AgendaMoreActions.jsx';
import AgendaPdfMenu from './AgendaPdfMenu.jsx';
import CategorySelect from './CategorySelect.jsx';
import { isAgendaFinalized } from '../backlog/agendaRules.js';
import type { ComponentProps, RefObject } from 'react';
import type { AgendaDetailOut } from '../../../core/apiTypes/index.js';

type MenuProps = ComponentProps<typeof AgendaMoreActions> & ComponentProps<typeof AgendaPdfMenu>;

interface OwnProps extends MenuProps {
  headingRef: RefObject<HTMLHeadingElement | null>;
  catNames: string[];
}

/** Title, state, and the two menus: PDFs, and everything else. */
export default function AgendaDetailHeader({
  me = null, agenda, setAgenda, headingRef, catNames, configuredCategories,
  loadAll, setSaveMsg, runOnce, askConfirm, onNavigate, handleStandalonePdfUpload,
}: OwnProps) {
  const final = isAgendaFinalized(agenda, configuredCategories);
  return (
    <div className="between gap-below">
      <div className="cluster-tight">
        <button type="button" className="btn sm" onClick={() => onNavigate('#agendas')}><span aria-hidden="true">←</span> Back to Agendas</button>
        <h1 ref={headingRef} tabIndex={-1} className="flush">
          <InlineEditable
            value={agenda.title}
            required
            title="Click to edit meeting name"
            onSave={async (next, was) => setAgenda(await api<AgendaDetailOut>(`/api/agendas/${agenda.id}`, {
              method: 'PATCH', body: JSON.stringify({ title: next }), opened: { title: was },
            }))}
          />
        </h1>
        {agenda.cancelled_at ? <Tag tone="danger">Cancelled</Tag> : <Tag tone={final ? 'ok' : 'neutral'}>{final ? 'Published' : 'Draft'}</Tag>}
        {agenda.amended_at && (
          <Tag tone="warn" title={`Amended ${formatDate(agenda.amended_at)}`}>Amended</Tag>
        )}
      </div>
      <div className="actions">
        <CategorySelect agenda={agenda} final={final} catNames={catNames} configuredCategories={configuredCategories} setAgenda={setAgenda} runOnce={runOnce} />
        <AgendaPdfMenu me={me} agenda={agenda} loadAll={loadAll} setSaveMsg={setSaveMsg} handleStandalonePdfUpload={handleStandalonePdfUpload} />
        <AgendaMoreActions
          me={me}
          agenda={agenda}
          setAgenda={setAgenda}
          configuredCategories={configuredCategories}
          setSaveMsg={setSaveMsg}
          runOnce={runOnce}
          askConfirm={askConfirm}
          onNavigate={onNavigate}
        />
      </div>
    </div>
  );
}

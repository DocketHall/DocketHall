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
import type { Ref } from 'react';
import CaseDocuments from './CaseDocuments.jsx';
import CaseForm from './CaseForm.jsx';
import CaseMessages from './CaseMessages.jsx';
import CaseReinspections from './CaseReinspections.jsx';
import CaseSummary from './CaseSummary.jsx';
import NovForm from './NovForm.jsx';
import type { ApplyCase } from './useCaseSelection.js';
import type { UserPayload } from '../../../core/types.js';
import type { Complaint } from '../types.js';

/** The open case panel beside the queue. Give it the case's id as `key`: what is typed belongs to one case. */
export default function CaseDetail({
  selected, applyCase, me, novOn, workOrdersOn, canDelete, canViewPrivate, headingRef, onClose, onDeleted, onOrderMade, onNoticeIssued,
}: {
  selected: Complaint;
  applyCase: ApplyCase;
  me?: UserPayload | null;
  novOn: boolean;
  workOrdersOn: boolean;
  canDelete: boolean;
  canViewPrivate: boolean;
  headingRef: Ref<HTMLHeadingElement>;
  onClose: () => void;
  onDeleted: () => void;
  onOrderMade: () => void;
  onNoticeIssued: () => void;
}) {
  const [showNov, setShowNov] = useState(false);
  return (
    <div className="card stack shrinkable">
      <CaseSummary selected={selected} canViewPrivate={canViewPrivate} headingRef={headingRef} onClose={onClose} />

      <CaseForm
        selected={selected}
        applyCase={applyCase}
        novOn={novOn}
        workOrdersOn={workOrdersOn}
        canDelete={canDelete}
        showNov={showNov}
        onToggleNov={() => setShowNov((v) => !v)}
        onDeleted={onDeleted}
        onOrderMade={onOrderMade}
      />

      {novOn && (
        <NovForm
          selected={selected}
          applyCase={applyCase}
          me={me}
          shown={showNov}
          onIssued={() => { setShowNov(false); onNoticeIssued(); }}
        />
      )}

      <CaseReinspections selected={selected} applyCase={applyCase} me={me} canDelete={canDelete} />

      <CaseDocuments selected={selected} applyCase={applyCase} canDelete={canDelete} />

      <CaseMessages selected={selected} applyCase={applyCase} />
    </div>
  );
}

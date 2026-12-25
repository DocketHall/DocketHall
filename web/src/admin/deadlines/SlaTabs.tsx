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
import { handleTabListKeyDown, tabAttrs } from '../../core/a11y.js';
import type { SlaRule, SlaSummary } from './types.js';

interface SlaTabsProps {
  tab: string;
  setTab: (tab: string) => void;
  summary: SlaSummary;
  rules: SlaRule[];
}

export default function SlaTabs({ tab, setTab, summary, rules }: SlaTabsProps) {
  return (
    <div className="tabs" role="tablist" aria-label="SLA and escalation sections" onKeyDown={handleTabListKeyDown}>
      <button role="tab" aria-selected={tab === 'alerts'} {...tabAttrs('sla', 'alerts', tab)} tabIndex={tab === 'alerts' ? 0 : -1}
        type="button"
        className={`btn sm${tab === 'alerts' ? ' active' : ''}`}
        onClick={() => setTab('alerts')}
      >
        <span>Active Alerts</span>
        {summary.total > 0 && (
          <span className="badge" style={{ background: summary.overdue > 0 ? 'var(--cd-red-100)' : 'var(--cd-amber-100)', color: summary.overdue > 0 ? 'var(--cd-red-800)' : 'var(--cd-amber-800)' }}>
            {summary.total}
          </span>
        )}
      </button>
      <button role="tab" aria-selected={tab === 'rules'} {...tabAttrs('sla', 'rules', tab)} tabIndex={tab === 'rules' ? 0 : -1} type="button" className={`btn sm${tab === 'rules' ? ' active' : ''}`} onClick={() => setTab('rules')}>
        SLA Rules ({rules.length})
      </button>
    </div>
  );
}

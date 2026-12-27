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
import BusyButton from '../../core/BusyButton.jsx';
import ReadinessCard from './ReadinessCard.jsx';
import type { useReadiness } from './useReadiness.js';

interface OnboardingTabProps {
  checklist: ReturnType<typeof useReadiness>;
  isAdmin: boolean;
}

export default function OnboardingTab({ checklist, isAdmin }: OnboardingTabProps) {
  const { readiness, readinessErr, loadReadiness, seedingDemo, seedDemo } = checklist;
  return (
  <div className="stack-lg">
      <ReadinessCard readiness={readiness} readinessErr={readinessErr} onRetry={loadReadiness} />

{isAdmin && <div className="card flush">
  <h2>One-Click Demo / Sample City Data</h2>
  <p className="muted gap-below flush-top">
    Evaluating DocketHall? Populate sample council agendas, a city code chapter, a welcome blog post, and a sample utility bill without overwriting any existing records.
  </p>
  <BusyButton
    type="button"
    className="btn primary"
    busy={seedingDemo}
    onClick={seedDemo}
  >
    {seedingDemo ? 'Loading Sample Data…' : 'Load Sample City Data'}
  </BusyButton>
</div>}
    </div>
  );
}

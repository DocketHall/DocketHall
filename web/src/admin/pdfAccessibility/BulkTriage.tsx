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

interface BulkTriageProps {
  selected: string[];
  bulkBusy: boolean;
  bulkResult: string;
  bulkTriage: (nextStatus: string) => void;
}

/**
 * Change several files at once. Only choices that are easy to take back are offered: exempt files cannot be selected,
 * because changing them discards the recorded exemption.
 */
export default function BulkTriage({ selected, bulkBusy, bulkResult, bulkTriage }: BulkTriageProps) {
  const unavailable = selected.length === 0;
  return (
    <div className="cluster-center gap-below small-text">
      <span>{selected.length} selected</span>
      <BusyButton className="btn sm" busy={bulkBusy} unavailable={unavailable} onClick={() => bulkTriage('archive_candidate')}>
        Set to Archive candidate
      </BusyButton>
      <BusyButton className="btn sm" busy={bulkBusy} unavailable={unavailable} onClick={() => bulkTriage('active')}>
        Set to Active
      </BusyButton>
      <span role="status">{bulkBusy ? 'Saving…' : bulkResult}</span>
    </div>
  );
}

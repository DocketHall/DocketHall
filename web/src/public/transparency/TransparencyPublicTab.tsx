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
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import LoadError from '../../core/LoadError.jsx';
import { usePublicResource } from '../../core/usePublicResource.js';
import TransparencySummary from './TransparencySummary.jsx';
import { ResponseTimeTable, PermitTurnaroundTable, FoiaComplianceTable } from './TransparencyTables.jsx';
import type { FoiaSummary, Performance, PerformanceSummary } from './types.js';
import type { PerformanceOut } from '../../core/apiTypes/index.js';

export default function TransparencyPublicTab() {
  const { data, error, loading, reload } = usePublicResource<PerformanceOut>('/api/public/performance', { fallback: 'Performance metrics are currently unavailable.' });

  if (loading) {
    return <div className="card"><LoadingSkeleton variant="table" label="Loading public performance dashboard…" /></div>;
  }
  if (!data) {
    return <div className="card"><LoadError message={error} onRetry={reload} /></div>;
  }

  const report: Performance = data;
  const s: Partial<PerformanceSummary> = report.summary || {};
  const foia: Partial<FoiaSummary> = s.foia || {};

  return (
    <div className="stack-lg">
      <TransparencySummary summary={s} foia={foia} />
      <ResponseTimeTable rows={report.complaints_by_category || []} />
      <PermitTurnaroundTable rows={report.permits_by_type || []} />
      <FoiaComplianceTable rows={report.foia_by_department || []} />
    </div>
  );
}

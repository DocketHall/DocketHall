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

import StatusBadge from '../../core/StatusBadge.jsx';
import Tag from '../../core/Tag.jsx';
import type { SpendingApprovalOut } from '../../core/apiTypes/index.js';

/** Whether it is open, and what needs a look: near or over its limit, or past its last day. */
export default function ApprovalBadges({ approval }: { approval: SpendingApprovalOut }) {
  const { status, level, ended } = approval;
  return (
    <span className="cluster-tight">
      <StatusBadge kind="spending_status" status={status} />
      {(level === 'near' || level === 'over') && (
        <StatusBadge kind="spending_level" status={level} variant={level === 'over' ? 'danger' : 'warn'} />
      )}
      {ended && <Tag tone="warn">Last day has passed</Tag>}
    </span>
  );
}

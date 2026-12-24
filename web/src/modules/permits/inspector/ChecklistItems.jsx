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

export default function ChecklistItems({ checklist, setChecklistStatus }) {
  return (
    <div>
      <h3 className="u-m-0-0-p5rem u-fs-100">Checklist Items</h3>
      {!checklist.length ? (
        <p className="muted u-m-0">No checklist items configured for this inspection.</p>
      ) : (
        <div className="u-display-grid u-gap-55">
          {checklist.map((item, idx) => (
            <div
              key={idx}
              className="u-p-p65rem-p75rem u-border-1px-solid-slate-200 u-radius-8px u-bg-slate-50 u-display-flex u-justify-space-between u-items-center u-gap-60 u-wrap-wrap"
            >
              <span className="u-fw-500 u-flex-1-1-220px">{item.item || item.label}</span>
              <div className="u-display-flex u-gap-35">
                {[
                  ['pass', 'Pass', 'var(--cd-green-700)'],
                  ['fail', 'Fail', 'var(--cd-red-700)'],
                  ['na', 'N/A', 'var(--cd-slate-600)'],
                ].map(([st, lbl, color]) => {
                  const active = item.status === st;
                  return (
                    <button
                      key={st}
                      type="button"
                      className="btn sm"
                      aria-pressed={active}
                      aria-label={`${lbl}: ${item.item || item.label}`}
                      onClick={() => setChecklistStatus(idx, st)}
                      style={{
                        minWidth: 56,
                        minHeight: 36,
                        fontWeight: 600,
                        background: active ? color : 'var(--cd-white)',
                        color: active ? 'var(--cd-white)' : 'var(--cd-slate-700)',
                        borderColor: active ? color : 'var(--cd-border-interactive)',
                      }}
                    >
                      {lbl}
                    </button>
                  );
                })}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

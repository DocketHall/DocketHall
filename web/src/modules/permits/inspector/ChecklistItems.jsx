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
      <h3 style={{ margin: '0 0 .5rem', fontSize: '1rem' }}>Checklist Items</h3>
      {!checklist.length ? (
        <p className="muted" style={{ margin: 0 }}>No checklist items configured for this inspection.</p>
      ) : (
        <div style={{ display: 'grid', gap: '.55rem' }}>
          {checklist.map((item, idx) => (
            <div
              key={idx}
              style={{
                padding: '.65rem .75rem',
                border: '1px solid var(--cd-slate-200)',
                borderRadius: 8,
                background: 'var(--cd-slate-50)',
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                gap: '.6rem',
                flexWrap: 'wrap',
              }}
            >
              <span style={{ fontWeight: 500, flex: '1 1 220px' }}>{item.item || item.label}</span>
              <div style={{ display: 'flex', gap: '.35rem' }}>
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

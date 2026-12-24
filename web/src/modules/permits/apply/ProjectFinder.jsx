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

import React, { useMemo } from 'react';
import { findBestUse, PROJECT_CATEGORIES } from './projectCategories.js';

/** The uses of the picked project category, matched on their names, else on their type's name. */
function useBucketUses(activeBucket, catalog) {
  return useMemo(() => {
    const bucket = PROJECT_CATEGORIES.find((b) => b.id === activeBucket);
    if (!bucket) return [];
    const typeNames = new Map((catalog.types || []).map((t) => [t.id, t.name]));
    const uses = catalog.uses || [];
    const byName = uses.filter((u) => bucket.match.test(u.name));
    return byName.length ? byName : uses.filter((u) => bucket.match.test(typeNames.get(u.permit_type_id) || ''));
  }, [activeBucket, catalog.types, catalog.uses]);
}

export default function ProjectFinder({ catalog, form }) {
  const {
    useId, projectDesc, projectGoal, goalHint, activeBucket,
    setTypeId, setUseId, setProjectDesc, setProjectGoal, setGoalHint, setActiveBucket,
  } = form;
  const bucketUses = useBucketUses(activeBucket, catalog);

  const findRightPermit = () => {
    const q = projectGoal.trim().toLowerCase();
    if (!q) return;
    const best = findBestUse(q, catalog);
    if (best) {
      setTypeId(String(best.permit_type_id));
      setUseId(String(best.id));
      if (!projectDesc.trim()) setProjectDesc(projectGoal.trim());
      setGoalHint(`Matched permit: ${best.name}`);
    } else {
      setGoalHint('No exact match found — please choose a permit type and use below.');
    }
  };

  return (
    <div style={{ marginBottom: '1rem', paddingBottom: '.9rem', borderBottom: '1px solid var(--cd-border)' }}>
      <h2 style={{ margin: '0 0 .35rem', fontSize: '1.05rem' }}>What Are You Trying to Do?</h2>
      <p className="muted" style={{ margin: '0 0 .65rem', fontSize: '.86rem' }}>
        Pick a project category or describe what you are building — we will show the permits that fit.
      </p>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '.55rem', marginBottom: '.65rem' }}>
        {PROJECT_CATEGORIES.map((b) => (
          <button
            key={b.id}
            type="button"
            aria-pressed={activeBucket === b.id}
            onClick={() => {
              setActiveBucket(b.id);
              setGoalHint('');
            }}
            style={{
              textAlign: 'left',
              padding: '.6rem .75rem',
              borderRadius: 8,
              border: activeBucket === b.id ? '2px solid var(--cd-primary)' : '1px solid var(--cd-border-interactive)',
              background: activeBucket === b.id ? 'var(--cd-tint)' : 'var(--cd-slate-50)',
              color: 'var(--cd-ink)',
              cursor: 'pointer',
            }}
          >
            <div style={{ fontWeight: 700, fontSize: '.88rem', marginBottom: '.2rem' }}>{b.title}</div>
            <div className="muted" style={{ fontSize: '.8rem', lineHeight: 1.35 }}>{b.examples}</div>
          </button>
        ))}
      </div>
      <label htmlFor="perm-goal">Not sure? Describe your project to find the right permit</label>
      <div className="row" style={{ gap: '.5rem', alignItems: 'center' }}>
        <input
          id="perm-goal"
          placeholder="e.g., Put up a 6-foot cedar fence along my back lot line"
          value={projectGoal}
          onChange={(e) => setProjectGoal(e.target.value)}
          style={{ flex: 1, minWidth: 220 }}
        />
        <button
          type="button"
          className="btn sm"
          onClick={findRightPermit}
        >
          Find Right Permit
        </button>
      </div>
      {bucketUses.length > 0 && (
        <div role="group" aria-label="Matching permits" className="actions" style={{ marginTop: '.65rem' }}>
          {bucketUses.map((u) => (
            <button
              key={u.id}
              type="button"
              className={`btn sm${String(u.id) === useId ? ' primary' : ''}`}
              aria-pressed={String(u.id) === useId}
              onClick={() => {
                setTypeId(String(u.permit_type_id));
                setUseId(String(u.id));
                setGoalHint(`Selected: ${u.name}`);
              }}
            >
              {u.name}
            </button>
          ))}
        </div>
      )}
      {goalHint && (
        <div className="muted" style={{ fontSize: '.82rem', marginTop: '.35rem' }} role="status">
          {goalHint}
        </div>
      )}
    </div>
  );
}

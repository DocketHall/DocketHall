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
    <div className="u-margin-bottom-1rem u-padding-bottom-0p9rem u-border-bottom-1px-solid-border">
      <h2 className="u-margin-0-0-0p35rem u-font-size-1p05rem">What Are You Trying to Do?</h2>
      <p className="muted u-margin-0-0-0p65rem u-font-size-0p86rem">
        Pick a project category or describe what you are building — we will show the permits that fit.
      </p>
      <div className="u-display-grid u-grid-template-columns-repeat-auto-fit-minmax-200px-1fr u-gap-0p55rem u-margin-bottom-0p65rem">
        {PROJECT_CATEGORIES.map((b) => (
          <button
            key={b.id}
            type="button"
            onClick={() => {
              setActiveBucket(b.id);
              setGoalHint('');
            }}
            style={{
              textAlign: 'left',
              padding: '.6rem .75rem',
              borderRadius: 8,
              border: activeBucket === b.id ? '2px solid var(--cd-primary)' : '1px solid var(--cd-border-interactive, #64748b)',
              background: activeBucket === b.id ? 'var(--cd-tint)' : 'var(--c-slate-50)',
              color: 'var(--c-1f2933)',
              cursor: 'pointer',
            }}
          >
            <div className="u-font-weight-700 u-font-size-0p88rem u-margin-bottom-0p2rem">{b.title}</div>
            <div className="muted u-font-size-0p8rem u-line-height-1p35">{b.examples}</div>
          </button>
        ))}
      </div>
      <div className="row u-gap-0p5rem u-align-items-center">
        <input
          aria-label="Describe your project to find the right permit"
          placeholder="Not sure? Describe your project (e.g., Put up a 6-foot cedar fence along my back lot line)"
          value={projectGoal}
          onChange={(e) => setProjectGoal(e.target.value)}
          className="u-flex-1 u-min-width-220px"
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
        <div role="group" aria-label="Matching permits" className="actions u-margin-top-0p65rem">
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
        <div className="muted u-font-size-0p82rem u-margin-top-0p35rem" role="status">
          {goalHint}
        </div>
      )}
    </div>
  );
}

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

import { useMemo, useState } from 'react';
import { findUses, PROJECT_CATEGORIES } from './projectCategories.js';
import type { Catalog, PermitUse } from '../detailTypes.js';
import type { ApplicationForm } from './application.js';

/** The uses of the picked project category, matched on their names, else on their type's name. */
function useBucketUses(activeBucket: string, catalog: Catalog) {
  return useMemo(() => {
    const bucket = PROJECT_CATEGORIES.find((b) => b.id === activeBucket);
    if (!bucket) return [];
    const typeNames = new Map((catalog.types || []).map((t) => [t.id, t.name]));
    const uses = catalog.uses || [];
    const byName = uses.filter((u) => bucket.match.test(u.name));
    return byName.length ? byName : uses.filter((u) => bucket.match.test(typeNames.get(u.permit_type_id) || ''));
  }, [activeBucket, catalog.types, catalog.uses]);
}

export default function ProjectFinder({ catalog, form, useId }: { catalog: Catalog; form: ApplicationForm; useId: string }) {
  const [goal, setGoal] = useState('');
  const [hint, setHint] = useState('');
  const [activeBucket, setActiveBucket] = useState('');
  const [found, setFound] = useState(''); // the description that a search filled in
  const bucketUses = useBucketUses(activeBucket, catalog);

  const choose = (use: PermitUse) => {
    form.set('permit_type_id', String(use.permit_type_id));
    form.set('permit_use_id', String(use.id));
  };

  const findRightPermit = () => {
    const q = goal.trim().toLowerCase();
    if (!q) return;
    const description = form.getValues().project_description;
    const [best, ...others] = findUses(q, catalog);
    // An earlier search's words are replaced; what the applicant wrote or changed is kept.
    const fromSearch = Boolean(found) && description === found;
    if (fromSearch || (best && !description.trim())) {
      form.set('project_description', goal.trim());
      setFound(goal.trim());
    }
    if (best) {
      choose(best);
      const also = [...new Set(others.map((u) => u.name))].filter((name) => name !== best.name).slice(0, 2).join('; ');
      setHint(`Matched permit: ${best.name}${also ? `. Also check: ${also}` : ''}`);
    } else {
      setHint('No exact match found — please choose a permit type and use below.');
    }
  };

  return (
    <div className="ruled gap-below">
      <h2 className="panel-title">What Are You Trying to Do?</h2>
      <p className="muted small-text gap-below flush-top">
        Pick a project category or describe what you are building — we will show the permits that fit.
      </p>
      <div className="card-grid gap-below">
        {PROJECT_CATEGORIES.map((b) => (
          <button
            key={b.id}
            type="button"
            aria-pressed={activeBucket === b.id}
            onClick={() => {
              setActiveBucket(b.id);
              setHint('');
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
            <div className="card-subject">{b.title}</div>
            <div className="muted small-text">{b.examples}</div>
          </button>
        ))}
      </div>
      <label htmlFor="perm-goal">Not sure? Describe your project to find the right permit</label>
      <div className="row inline-row">
        <input
          id="perm-goal"
          placeholder="e.g., Put up a 6-foot cedar fence along my back lot line"
          value={goal}
          onChange={(e) => setGoal(e.target.value)}
          className="field-lg"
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
        <div role="group" aria-label="Matching permits" className="actions gap-above-sm">
          {bucketUses.map((u) => (
            <button
              key={u.id}
              type="button"
              className={`btn sm${String(u.id) === useId ? ' primary' : ''}`}
              aria-pressed={String(u.id) === useId}
              onClick={() => {
                choose(u);
                setHint(`Selected: ${u.name}`);
              }}
            >
              {u.name}
            </button>
          ))}
        </div>
      )}
      {hint && (
        <div className="muted help-text" role="status">
          {hint}
        </div>
      )}
    </div>
  );
}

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

import React, { useEffect, useState } from 'react';
import Tag from './Tag.jsx';
import { fileProblems, isCheckedFile } from './fileProblems.js';

/** For staff, beside a stored file: what a screen reader would have trouble with. It never blocks anything. */
export default function FileCheckNote({ url, name }: { url: string; name: string }) {
  const [result, setResult] = useState<{ problems: string[]; failed?: never } | { failed: true; problems?: never } | null>(null);
  useEffect(() => {
    if (!isCheckedFile(name)) return undefined;
    let active = true;
    fileProblems(url, name).then(
      (problems: string[]) => active && setResult({ problems }),
      () => active && setResult({ failed: true }),
    );
    return () => { active = false; };
  }, [url, name]);

  if (result?.failed) return <div className="muted small-text">{name} could not be checked for accessibility.</div>;
  if (!result?.problems.length) return null;
  return (
    <details className="small-text">
      <summary><Tag tone="warn">Accessibility warning</Tag><span className="sr-only"> for {name}</span></summary>
      <ul className="sublist">{result.problems.map((p) => <li key={p}>{p}</li>)}</ul>
    </details>
  );
}

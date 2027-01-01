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

import React, { useEffect, useRef, useState } from 'react';
import { sendHelpFeedback } from './helpFeedback.js';
import { focusElement } from './useViewFocus.js';

// Give it `key={slug}`, so that each guide asks afresh.
export default function HelpFeedback({ slug }: { slug: string }) {
  const [answered, setAnswered] = useState(false);
  const statusRef = useRef<HTMLSpanElement>(null);
  // The buttons are gone once one is pressed.
  useEffect(() => { if (answered) focusElement(statusRef.current); }, [answered]);
  const answer = (kind: string) => { setAnswered(true); void sendHelpFeedback(kind, slug); };
  return (
    <div className="cluster-center divided help-no-print">
      <span ref={statusRef} role="status">{answered ? 'Thank you for telling us.' : 'Was this helpful?'}</span>
      {!answered && (
        <>
          <button type="button" className="btn sm" onClick={() => answer('helpful')}>Yes</button>
          <button type="button" className="btn sm" onClick={() => answer('unhelpful')}>No</button>
        </>
      )}
    </div>
  );
}

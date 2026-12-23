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
import { sendHelpFeedback } from './helpFeedback.js';

export default function HelpFeedback({ slug }) {
  const [answered, setAnswered] = useState(false);
  useEffect(() => setAnswered(false), [slug]);
  const answer = (kind) => { setAnswered(true); sendHelpFeedback(kind, slug); };
  return (
    <div className="help-feedback help-no-print">
      <span role="status">{answered ? 'Thank you for telling us.' : 'Was this helpful?'}</span>
      {!answered && (
        <>
          <button type="button" className="btn sm" onClick={() => answer('helpful')}>Yes</button>
          <button type="button" className="btn sm" onClick={() => answer('unhelpful')}>No</button>
        </>
      )}
    </div>
  );
}

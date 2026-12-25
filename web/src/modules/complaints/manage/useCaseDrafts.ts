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

import { useCallback, useState } from 'react';
import { emptyNov, emptyReinspection } from './caseForms.js';
import type { UserPayload } from '../../../core/types.js';

/** Unsent drafts for the open case, and the persistent form errors. */
export function useCaseDrafts(me?: UserPayload | null) {
  const [showNov, setShowNov] = useState(false);
  const [novForm, setNovForm] = useState(() => emptyNov(me));
  const [docConfidential, setDocConfidential] = useState(false);
  const [docCategory, setDocCategory] = useState('investigation_report');
  const [msgText, setMsgText] = useState('');
  const [msgInternal, setMsgInternal] = useState(false);
  const [reinspForm, setReinspForm] = useState(() => emptyReinspection(me));
  // Persistent form errors (the toast alone is not tied to a field).
  const [errors, setErrors] = useState<Record<string, unknown>>({});
  const setError = useCallback((key: string, value: unknown) => setErrors((prev) => ({ ...prev, [key]: value })), []);

  // Drafts belong to one case: a reply or notice must never follow staff to another one.
  function resetCaseDrafts() {
    setShowNov(false);
    setNovForm(emptyNov(me));
    setReinspForm(emptyReinspection(me));
    setMsgText('');
    setMsgInternal(false);
    setDocConfidential(false);
    setDocCategory('investigation_report');
    setErrors({});
  }

  const hasDrafts = Boolean(msgText.trim())
    || JSON.stringify(novForm) !== JSON.stringify(emptyNov(me))
    || JSON.stringify(reinspForm) !== JSON.stringify(emptyReinspection(me));

  return {
    hasDrafts, showNov, setShowNov, novForm, setNovForm, docConfidential, setDocConfidential, docCategory, setDocCategory,
    msgText, setMsgText, msgInternal, setMsgInternal, reinspForm, setReinspForm, errors, setError, resetCaseDrafts,
  };
}

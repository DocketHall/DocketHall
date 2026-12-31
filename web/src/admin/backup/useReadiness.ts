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

import { useCallback, useEffect, useState } from 'react';
import { api } from '../../core/api.js';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { useToast } from '../../core/toast.jsx';
import type { Readiness } from './types.js';
import { counted } from '../../core/words.js';
import type { ReadinessOut, SamplesAddedOut } from '../../core/apiTypes/index.js';

/** The launch checklist and the sample data loader. */
export function useReadiness() {
  const showToast = useToast();
  const [readiness, setReadiness] = useState<Readiness | null>(null);
  const [readinessErr, setReadinessErr] = useState('');
  const [seedingDemo, setSeedingDemo] = useState(false);

  const loadReadiness = useCallback(async () => {
    setReadinessErr('');
    try {
      const d = await api<ReadinessOut>('/api/backup/readiness');
      setReadiness(d);
    } catch (err) {
      setReadinessErr((err as Error).message || 'Unable to load readiness checks');
    }
  }, []);

  useEffect(() => { void loadReadiness(); }, [loadReadiness]);

  const seedDemo = async () => {
    if (!(await confirmAction({
      title: 'Load the sample data?',
      message: 'Made-up agendas, notices and other records are added, and residents can see the public ones. Nothing you have is changed. To remove them, delete each one.',
      confirmLabel: 'Load Sample Data',
    }))) return;
    setSeedingDemo(true);
    try {
      const res = await api<SamplesAddedOut>('/api/backup/seed-demo', { method: 'POST' });
      const total = Object.values(res.seeded || {}).reduce((a, b) => a + b, 0);
      showToast(total > 0 ? `Loaded ${counted(total, 'sample item group')}` : 'Sample data already present (nothing overwritten)', 'ok');
      await loadReadiness();
    } catch (err) {
      showToast((err as Error).message || 'Failed to seed demo data', 'error');
    } finally {
      setSeedingDemo(false);
    }
  };

  return { readiness, readinessErr, loadReadiness, seedingDemo, seedDemo };
}

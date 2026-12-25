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

import { useEffect, useMemo, useRef, useState } from 'react';
import { useToast } from '../../../core/toast.jsx';
import { useUrlItemId, useUrlTab } from '../../../core/useUrlTab.js';
import { announce } from '../../../core/announce.js';
import { useViewFocus } from '../../../core/useViewFocus.js';
import { useKeepFocus } from '../../../core/useKeepFocus.js';
import { FIELD_TABS, inspectorStorageKeys, readJsonStorage } from './storage.js';
import type { ChecklistEntry, MapParcel, Me } from '../detailTypes.js';
import type { Drafts, FieldPhoto, QueuedInspection } from './storage.js';

type ItemIdHook = (
  baseSection: string, initialId?: number | null, options?: { within?: string; closed?: string },
) => [number | null, (id: number | null, options?: { skipUrl?: boolean; guard?: boolean }) => void];

export type InspectorState = ReturnType<typeof useInspectorState>;

export function useInspectorState({ me, initialTab, initialInspectionId }: {
  me?: Me | null; initialTab?: string; initialInspectionId?: number | null;
}) {
  const { scope, draftsKey, cacheKey, parcelsKey } = useMemo(() => inspectorStorageKeys(me), [me]);
  const [queue, setQueue] = useState(() => readJsonStorage<QueuedInspection[]>(cacheKey, []));
  const [drafts, setDrafts] = useState(() => readJsonStorage<Drafts>(draftsKey, {}));
  const [online, setOnline] = useState(() => (typeof navigator !== 'undefined' ? navigator.onLine : true));
  const [tab, setTab] = useUrlTab('field-inspector', FIELD_TABS, 'today', initialTab);
  const [search, setSearch] = useState('');
  // The hook is JavaScript, where the pair it returns reads as an array of either.
  const [selectedId, setSelectedId] = (useUrlItemId as ItemIdHook)(`field-inspector/${tab}`, initialInspectionId, {
    within: 'field-inspector', closed: tab === 'today' ? 'field-inspector' : `field-inspector/${tab}`,
  });
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const syncingRef = useRef(false);
  const [parcels, setParcels] = useState(() => readJsonStorage<MapParcel[]>(parcelsKey, []));

  // Active inspection form state
  const [checklist, setChecklist] = useState<ChecklistEntry[]>([]);
  const [result, setResult] = useState('scheduled');
  const [notes, setNotes] = useState('');
  const [signedBy, setSignedBy] = useState('');
  const [signatureData, setSignatureData] = useState('');
  const [photos, setPhotos] = useState<FieldPhoto[]>([]); // every photo on this device not yet uploaded
  const [busy, setBusy] = useState(false);
  const [loadError, setLoadError] = useState('');
  const [formError, setFormError] = useState<string | Error>('');
  const [syncErrors, setSyncErrors] = useState<string[]>([]);
  const draftsRef = useRef(drafts);
  const uploadingRef = useRef(new Set<string>());
  const toast = useToast();

  const headingRef = useViewFocus(selectedId);
  const keepRef = useKeepFocus();
  const wasOnline = useRef(online);
  useEffect(() => {
    if (wasOnline.current === online) return;
    wasOnline.current = online;
    announce(online ? 'Back online.' : 'Offline. Drafts are saved on this device.');
  }, [online]);

  return { me, syncingRef, draftsRef, uploadingRef, toast, headingRef, keepRef, wasOnline, scope, draftsKey, cacheKey, parcelsKey, queue, setQueue, drafts, setDrafts, online, setOnline, tab, setTab, search, setSearch, selectedId, setSelectedId, loading, setLoading, syncing, setSyncing, parcels, setParcels, checklist, setChecklist, result, setResult, notes, setNotes, signedBy, setSignedBy, signatureData, setSignatureData, photos, setPhotos, busy, setBusy, loadError, setLoadError, formError, setFormError, syncErrors, setSyncErrors };
}

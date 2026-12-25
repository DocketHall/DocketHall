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


import { useState } from 'react';
import { useUnsavedChanges } from '../../../core/unsavedChanges.js';

/**
 * What has been typed or chosen but not saved, outside the record forms. It is held by the
 * workspace so that it survives switching tabs, whose addresses are under `within`.
 */
export type WorkspaceDrafts = ReturnType<typeof useWorkspaceDrafts>;

export function useWorkspaceDrafts(within?: string) {
  const [linkError, setLinkError] = useState<unknown>(null);
  const [reviewError, setReviewError] = useState<unknown>(null);
  const [detailsError, setDetailsError] = useState<unknown>(null);
  const [sendError, setSendError] = useState<unknown>(null);
  const [watchersBusy, setWatchersBusy] = useState(false);
  const [linkTargetId, setLinkTargetId] = useState('');
  const [linkRel, setLinkRel] = useState('enabled_by');
  // Send for review popover state
  const [sendReviewOpen, setSendReviewOpen] = useState(false);
  const [sendUserIds, setSendUserIds] = useState<number[]>([]);
  const [sendMsg, setSendMsg] = useState('');
  const [sendBusy, setSendBusy] = useState(false);
  const [asBuiltNote, setAsBuiltNote] = useState('');
  // The other drafts' fields stay on screen in every tab, where the guard sees them.
  useUnsavedChanges(Boolean(linkTargetId), { within });
  return {
    linkError, setLinkError, reviewError, setReviewError, detailsError, setDetailsError, sendError, setSendError,
    watchersBusy, setWatchersBusy, linkTargetId, setLinkTargetId, linkRel, setLinkRel,
    sendReviewOpen, setSendReviewOpen, sendUserIds, setSendUserIds, sendMsg, setSendMsg, sendBusy, setSendBusy,
    asBuiltNote, setAsBuiltNote,
  };
}

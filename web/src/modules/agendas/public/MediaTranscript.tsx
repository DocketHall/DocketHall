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

import React, { useCallback, useState } from 'react';
import LoadError from '../../../core/LoadError.jsx';
import { useLoad } from '../../../core/useLoad.js';
import { api } from '../../../core/api.js';
import type { PublicAgendaOut } from '../../../core/apiTypes/index.js';

interface MediaTranscriptProps {
  media: { id: number; title: string; media_transcript?: string };
}

/** "Read transcript" beside the player. Fetches the text unless the record already has it. */
export default function MediaTranscript({ media }: MediaTranscriptProps) {
  const [text, setText] = useState(media.media_transcript || '');
  const load = useCallback(async () => {
    if (!media.media_transcript) setText((await api<PublicAgendaOut>(`/api/agendas/public/${media.id}`))?.media_transcript || '');
  }, [media.id, media.media_transcript]);
  const { loadError, reload } = useLoad(load);

  return (
    <details className="gap-above-sm">
      <summary className="strong">Read transcript</summary>
      {loadError
        ? <LoadError what="The transcript" onRetry={reload} />
        : <div className="scroll-y keep-lines gap-above-sm" tabIndex={0} role="region" aria-label={`Transcript of ${media.title}`}>{text || <span role="status">Loading transcript…</span>}</div>}
    </details>
  );
}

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

/**
 * Read the assistant's server-sent events to the end.
 * @param {Response} resp
 * @param {(name: string, payload: any) => void} onProgress every event but the last word
 * @param {string} [fallbackError] said when an error event carries no detail
 * @returns {Promise<{finalPayload: any, streamErr: string | null}>}
 */
export async function readCommandStream(resp, onProgress, fallbackError = 'AI request failed') {
  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let buf = '';
  let finalPayload = null;
  let streamErr = null;

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true });
    const blocks = buf.split('\n\n');
    buf = blocks.pop() || '';
    for (const block of blocks) {
      let evName = 'message';
      const dataLines = [];
      for (const line of block.split('\n')) {
        if (line.startsWith('event:')) evName = line.slice(6).trim();
        else if (line.startsWith('data:')) dataLines.push(line.slice(5).trim());
      }
      if (!dataLines.length) continue;
      let payload = {};
      try {
        payload = JSON.parse(dataLines.join('\n'));
      } catch {
        continue;
      }
      if (evName === 'done') {
        finalPayload = payload;
      } else if (evName === 'error') {
        streamErr = payload.detail || fallbackError;
      } else {
        onProgress(evName, payload);
      }
    }
  }
  return { finalPayload, streamErr };
}

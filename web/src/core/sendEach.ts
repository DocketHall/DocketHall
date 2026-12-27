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

export interface FailedFile {
  file: File;
  message: string;
}

/** Send several files one after another. One that is refused does not stop the others. Gives back those that were not accepted. */
export async function sendEach(files: Iterable<File>, send: (file: File) => Promise<unknown>): Promise<FailedFile[]> {
  const failed: FailedFile[] = [];
  for (const file of files) {
    try {
      await send(file);
    } catch (err) {
      failed.push({ file, message: (err as Error).message }); // what a failed request or upload throws is an Error
    }
  }
  return failed;
}

/** Each file that was not accepted, by its name, with the reason. */
export const nameFailed = (failed: FailedFile[]) => failed.map((f) => `"${f.file.name}": ${f.message}`).join('; ');

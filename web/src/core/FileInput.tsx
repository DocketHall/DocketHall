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

import React, { useId, useState } from 'react';
import type { ChangeEvent, ComponentProps, ReactNode } from 'react';
import { sortFiles, useUploadKind } from './uploadKinds.js';

type InputProps = Omit<ComponentProps<'input'>, 'type' | 'accept' | 'capture'>;

interface FileInputProps extends InputProps {
  /** The kind of file, by its name in api/app/storage/file_types.py in small letters. */
  kind: string;
  /** Opens the camera of a phone, and takes any picture. */
  camera?: boolean;
  /** The text about size and type is already beside another box for the same files. */
  quiet?: boolean;
}

/** Leave only these files in the box. */
function keepOnly(box: HTMLInputElement, files: File[]) {
  if (!files.length) { box.value = ''; return; }
  const kept = new DataTransfer();
  files.forEach((file) => kept.items.add(file));
  box.files = kept.files;
}

/** What every file box does: offer the right files, say how large they may be, and refuse a larger, an empty or another one before it is sent. */
function useFileBox({ kind, camera, quiet, id, onChange, 'aria-describedby': describedBy, ...rest }: FileInputProps, brief: boolean) {
  const autoId = useId();
  const [problem, setProblem] = useState('');
  const rules = useUploadKind(kind);
  const boxId = id || autoId;
  const said = rules && !quiet;
  const input: ComponentProps<'input'> = {
    ...rest,
    id: boxId,
    type: 'file',
    accept: camera ? 'image/*' : rules?.accept,
    capture: camera ? 'environment' : undefined,
    'aria-invalid': problem ? true : undefined,
    'aria-describedby': [describedBy, said && `${boxId}-rules`, problem && `${boxId}-problem`].filter(Boolean).join(' ') || undefined,
    onChange: (e: ChangeEvent<HTMLInputElement>) => {
      const { fit, problem: found } = sortFiles(kind, e.target.files, { pictures: camera });
      setProblem(found);
      if (found) keepOnly(e.target, fit);
      // A form hears that the box is empty now. A button that sends at once has nothing to do.
      if (!found || fit.length || !brief) onChange?.(e);
    },
  };
  const note = (
    <>
      {said && <span id={`${boxId}-rules`} className="field-hint">{brief || camera ? rules.size : `${rules.types}, ${rules.size}`}</span>}
      {problem && <span id={`${boxId}-problem`} className="error-msg" role="alert">{problem}</span>}
    </>
  );
  return { input, note };
}

/**
 * A box to choose a file. Give it its label as any other control, with `Field` or `htmlFor`.
 * One that another button opens is `hidden`, and says only the size.
 */
export default function FileInput(props: FileInputProps) {
  const { input, note } = useFileBox(props, Boolean(props.hidden));
  return <><input {...input} />{note}</>;
}

interface FileButtonProps extends Omit<FileInputProps, 'children'> {
  children: ReactNode;
  busy?: boolean;
}

/** A button that asks for a file. `className` is how the button looks. */
export function FileButton({ children, className = 'btn sm', busy = false, onChange, ...props }: FileButtonProps) {
  const { input, note } = useFileBox({ ...props, onChange: (e) => { if (!busy) onChange?.(e); } }, true);
  return (
    <span className="file-button">
      <label className={className}>
        {children}
        <input {...input} className="sr-only" aria-disabled={busy || undefined} onClick={(e) => { if (busy) e.preventDefault(); }} />
      </label>
      {note}
    </span>
  );
}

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

import React from 'react';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import Field from '../Field.jsx';
import FileInput, { FileButton } from '../FileInput.jsx';
import { ToastProvider } from '../toast.jsx';
import { setUploadKinds, useFileCheck } from '../uploadKinds.js';
import { fileOf, pick, serveUploadKind } from '../../test/uploadKinds.js';

const names = (e) => Array.from(e.target.files).map((file) => file.name);

it('waits for the server, then offers what it takes and says how large a file may be', () => {
  setUploadKinds({});
  render(<Field label="Plan" hint="One sheet."><FileInput kind="plan" /></Field>);
  const box = screen.getByLabelText('Plan');
  expect(box).not.toHaveAttribute('accept');
  expect(box).toHaveAccessibleDescription('One sheet.');
  act(() => serveUploadKind('plan', { megabytes: 50 }));
  expect(box).toHaveAttribute('accept', '.pdf,.png');
  expect(box).toHaveAccessibleDescription('One sheet. PDF or PNG, 50 MB or smaller');
  act(() => setUploadKinds(undefined)); // an answer without them, such as a saved colour
  expect(box).toHaveAttribute('accept', '.pdf,.png');
});

it('takes a file at the limit, and goes on without a larger one', () => {
  serveUploadKind('plan');
  const heard = vi.fn((e) => names(e));
  render(<Field label="Plan"><FileInput kind="plan" multiple onChange={heard} /></Field>);
  const box = screen.getByLabelText('Plan');
  pick(box, fileOf('a.pdf', 8));
  expect(heard).toHaveLastReturnedWith(['a.pdf']);
  expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  pick(box, fileOf('a.pdf', 1), fileOf('big.pdf', 8, 1), fileOf('huge.pdf', 9));
  expect(screen.getByRole('alert')).toHaveTextContent('big.pdf, huge.pdf: The file must be 8 MB or smaller');
  expect(box).toBeInvalid();
  expect(box).toHaveAccessibleDescription(/big\.pdf/);
  expect(heard).toHaveLastReturnedWith(['a.pdf']);
  pick(box, fileOf('big.pdf', 9));
  expect(heard).toHaveLastReturnedWith([]); // so that the form does not keep the file chosen before
  pick(box, fileOf('b.pdf', 1));
  expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  expect(box).toBeValid();
});

it('holds some endings to a lower limit', () => {
  serveUploadKind('import', { accept: '.pdf,.zip', megabytes: 100, smaller: { accept: '.pdf', max_bytes: 50 * 1024 * 1024, too_large: 'The file must be 50 MB or smaller' } });
  const heard = vi.fn((e) => names(e));
  render(<FileInput kind="import" aria-label="Code" multiple onChange={heard} />);
  pick(screen.getByLabelText('Code'), fileOf('a.pdf', 50), fileOf('B.PDF', 50, 1), fileOf('c.zip', 100), fileOf('d.zip', 100, 1));
  expect(heard).toHaveLastReturnedWith(['a.pdf', 'c.zip']);
  expect(screen.getByRole('alert')).toHaveTextContent('B.PDF: The file must be 50 MB or smaller. d.zip: The file must be 100 MB or smaller');
});

it('refuses an empty file and one of another type, unless the server says what to send instead', () => {
  serveUploadKind('plan');
  const heard = vi.fn((e) => names(e));
  render(<><FileInput kind="plan" aria-label="Plan" multiple onChange={heard} /><FileInput kind="plan" aria-label="Photo" camera onChange={heard} /></>);
  pick(screen.getByLabelText('Plan'), fileOf('a.PDF', 1), fileOf('setup.exe', 1), new File([], 'nothing.pdf'));
  expect(heard).toHaveLastReturnedWith(['a.PDF']);
  expect(screen.getByRole('alert')).toHaveTextContent('setup.exe: Send a PDF or PNG file. nothing.pdf: The file is empty');
  pick(screen.getByLabelText('Photo'), fileOf('IMG_1.heic', 1));
  expect(heard).toHaveLastReturnedWith(['IMG_1.heic']);
  setUploadKinds({ plan: { accept: '.pdf', types: 'PDF', size: '8 MB or smaller', max_bytes: 9e6, too_large: 'x', wrong_type: 'Send a PDF file', not_offered: '.doc' } });
  pick(screen.getByLabelText('Plan'), fileOf('old.doc', 1), fileOf('b.png', 1));
  expect(heard).toHaveLastReturnedWith(['old.doc']);
});

it('sends nothing from a button when the file is too large or the page is busy', () => {
  serveUploadKind('plan');
  const send = vi.fn((e) => names(e));
  const { rerender } = render(<FileButton kind="plan" onChange={send}>Upload Plan</FileButton>);
  const box = screen.getByLabelText('Upload Plan');
  expect(screen.getByText('8 MB or smaller')).toBeInTheDocument();
  pick(box, fileOf('big.pdf', 9));
  expect(send).not.toHaveBeenCalled();
  expect(screen.getByRole('alert')).toHaveTextContent('big.pdf');
  pick(box, fileOf('big.pdf', 9), fileOf('a.pdf', 1));
  expect(send.mock.results.map((r) => r.value)).toEqual([['a.pdf']]);
  expect(screen.getByRole('alert')).toHaveTextContent('big.pdf');
  send.mockClear();
  rerender(<FileButton kind="plan" onChange={send} busy>Upload Plan</FileButton>);
  expect(box).toHaveAttribute('aria-disabled', 'true');
  expect(fireEvent.click(box)).toBe(false);
  pick(box, fileOf('a.pdf', 1));
  expect(send).not.toHaveBeenCalled();
  rerender(<FileButton kind="plan" onChange={send}>Upload Plan</FileButton>);
  expect(fireEvent.click(box)).toBe(true);
  pick(box, fileOf('a.pdf', 1));
  expect(send).toHaveReturnedWith(['a.pdf']);
});

it('opens the camera of a phone, and says nothing twice', () => {
  serveUploadKind('plan');
  render(<><FileInput kind="plan" camera aria-label="Photo" /><FileInput kind="plan" quiet hidden aria-label="Folder" /></>);
  expect(screen.getByLabelText('Photo')).toHaveAttribute('accept', 'image/*');
  expect(screen.getByLabelText('Photo')).toHaveAttribute('capture', 'environment');
  expect(screen.getByLabelText('Folder')).not.toHaveAttribute('capture');
  expect(screen.getByLabelText('Folder')).not.toHaveAttribute('aria-describedby');
  expect(screen.getAllByText(/8 MB or smaller/)).toHaveLength(1);
  expect(screen.getByLabelText('Photo')).toHaveAccessibleDescription('8 MB or smaller'); // it takes only pictures
});

it('holds dropped files to the same size', async () => {
  serveUploadKind('plan');
  const took = vi.fn();
  function Page() {
    const fitFiles = useFileCheck('plan');
    return <button type="button" onDrop={(e) => took(fitFiles(e.dataTransfer.files))}>Drop here</button>;
  }
  render(<ToastProvider><Page /></ToastProvider>);
  const drop = (...files) => fireEvent.drop(screen.getByText('Drop here'), { dataTransfer: { files } });
  const small = fileOf('a.pdf', 8);
  drop(small);
  expect(took).toHaveBeenLastCalledWith([small]);
  expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  drop(small, fileOf('big.pdf', 9));
  expect(took).toHaveBeenLastCalledWith([small]);
  await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('big.pdf: The file must be 8 MB or smaller'));
});

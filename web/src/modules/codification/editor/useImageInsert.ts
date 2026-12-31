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
import { api } from '../../../core/api.js';
import { sameSiteImageSrc } from '../../../core/safeUrl.js';
import type { RefObject } from 'react';
import type { ShowToast } from '../../../core/toast.jsx';
import type { SectionImageOut } from '../../../core/apiTypes/index.js';

/** The Insert Image dialog's state. It is kept by the editor, so closing the dialog keeps what was typed. */
interface ImageInsertOptions {
  sectionId: number;
  body: string;
  setBody: (body: string) => void;
  taRef: RefObject<HTMLTextAreaElement | null>;
  showToast: ShowToast;
}

export type ImageInsert = ReturnType<typeof useImageInsert>;

export function useImageInsert({ sectionId, body, setBody, taRef, showToast }: ImageInsertOptions) {
  const [imgModalOpen, setImgModalOpen] = useState(false);
  const [imgFile, setImgFile] = useState<File | null>(null);
  const [imgUrlInput, setImgUrlInput] = useState('');
  const [imgAlt, setImgAlt] = useState('');
  const [imgCaption, setImgCaption] = useState('');
  const [imgBusy, setImgBusy] = useState(false);
  const [imgErr, setImgErr] = useState('');

  /** Nothing stays from the last time, however the dialog was closed. */
  const openImageDialog = () => {
    setImgFile(null);
    setImgUrlInput('');
    setImgAlt('');
    setImgCaption('');
    setImgErr('');
    setImgModalOpen(true);
  };

  const insertImageMarkdown = (url: string, alt: string, caption = '') => {
    // No filler: an empty description is reported to staff by the accessibility check.
    const cleanAlt = (alt || '').replace(/[[\]]/g, '').trim();
    const capLine = caption && caption.trim() ? `\n*${caption.trim()}*` : '';
    const el = taRef.current;
    const src = String(body || '');
    const start = el ? el.selectionStart : src.length;
    const end = el ? el.selectionEnd : src.length;
    const needBefore = start > 0 && src[start - 1] !== '\n' ? '\n\n' : (start > 1 && src[start - 2] !== '\n' ? '\n' : '');
    const snippet = `${needBefore}![${cleanAlt}](${url})${capLine}\n\n`;
    const next = `${src.slice(0, start)}${snippet}${src.slice(end)}`;
    setBody(next);
    setImgModalOpen(false);
    requestAnimationFrame(() => {
      if (!taRef.current) return;
      taRef.current.focus();
      const pos = start + snippet.length;
      taRef.current.setSelectionRange(pos, pos);
    });
  };

  const handleUploadImage = async () => {
    if (!imgFile) {
      setImgErr('Select an image file (PNG, JPEG, GIF, or WEBP).');
      return;
    }
    if (!imgAlt.trim()) {
      setImgErr('Alternative (Alt) Text is required for accessibility.');
      return;
    }
    setImgBusy(true);
    setImgErr('');
    try {
      const fd = new FormData();
      fd.append('file', imgFile);
      const res = await api<SectionImageOut>(`/api/codification/sections/${sectionId}/images`, {
        method: 'POST',
        body: fd,
      });
      if (res?.url) {
        insertImageMarkdown(res.url, imgAlt, imgCaption);
        showToast('Image uploaded and inserted into section text', 'ok');
      }
    } catch (err) {
      // api() rejects with an Error.
      setImgErr((err as Error).message || 'Image upload failed');
    } finally {
      setImgBusy(false);
    }
  };

  const insertFromUrl = () => {
    const clean = sameSiteImageSrc(imgUrlInput);
    if (!clean) {
      setImgErr('Use an image stored on this site, such as /api/gallery/public/photos/12/image. To use a picture from elsewhere, upload it above.');
      return;
    }
    if (!imgAlt.trim()) {
      setImgErr('Alternative (Alt) Text is required for accessibility.');
      return;
    }
    insertImageMarkdown(clean, imgAlt, imgCaption);
  };

  return {
    openImageDialog, imgModalOpen, setImgModalOpen, setImgFile, imgUrlInput, setImgUrlInput, imgAlt, setImgAlt,
    imgCaption, setImgCaption, imgBusy, imgErr, setImgErr, handleUploadImage, insertFromUrl,
  };
}

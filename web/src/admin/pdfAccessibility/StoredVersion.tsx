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

import React, { useEffect, useState } from 'react';
import { useWatch } from 'react-hook-form';
import { api } from '../../core/api.js';
import BusyButton from '../../core/BusyButton.jsx';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import Field from '../../core/Field.jsx';
import Form from '../../core/Form.jsx';
import { refresh } from '../../core/loaded.js';
import { useDialog } from '../../core/ModalDialog.jsx';
import { publicStream } from '../../core/publicFetch.js';
import Tag from '../../core/Tag.jsx';
import type { Tone } from '../../core/Tag.jsx';
import { useToast } from '../../core/toast.jsx';
import { WEB_VERSION_LABELS } from './constants.js';
import { savedPreview } from './previewContent.js';
import PreviewPanes from './PreviewPanes.jsx';
import { ConversionNotices, PreviewCard, PreviewHeader, Unconverted } from './PreviewParts.jsx';
import SignOff from './SignOff.jsx';
import { useDraftForm } from './useDraftForm.js';
import { checkAgain, useSignOffForm } from './useSignOffForm.js';
import WebVersionEditor from './WebVersionEditor.jsx';
import { convertStoredPdf, loadVersion, versionUrl } from './webVersions.js';
import type { Version } from './webVersions.js';
import type { AuditItem, Companion } from './types.js';
import type { WebVersionOut } from '../../core/apiTypes/index.js';

const DRAFT_FORM = 'pdf-web-version-form';
const BADGES: Partial<Record<string, Tone>> = { approved: 'ok', stale: 'danger' };

function Facts({ item, companion }: { item: AuditItem; companion: Companion | null }) {
  if (!companion) return null;
  return (
    <>
      <Tag tone={BADGES[companion.status] || 'warn'}>
        Web version: {WEB_VERSION_LABELS[companion.status] || companion.status}
      </Tag>
      {companion.status === 'approved' && (
        <a href={`/api/pdf/public/companions/${item.source_type}/${item.source_id}`} target="_blank" rel="noreferrer">
          Public link (opens in new tab)
        </a>
      )}
    </>
  );
}

function StateNotices({ companion, preview }: Version) {
  return (
    <>
      <p className="gap-below flush-top small-text">
        {preview.saved
          ? (companion?.status === 'approved' ? 'This is the published web version.' : 'This is the saved web version. Residents see it once it is approved.')
          : `This is a new conversion and is not saved.${companion ? ' The saved version has not changed.' : ''}`}
      </p>
      {preview.saved && companion?.status === 'stale' && (
        <div className="error-msg gap-below" role="alert">
          {companion.repaired_source_sha256
            ? 'The PDF was fixed after this version was saved, but its content is the same. Select Edit, check the text, save it for the new file, then approve it.'
            : 'The PDF changed after this version was saved, so it cannot be approved. Convert the PDF again and review the result.'}
        </div>
      )}
      {preview.saved && companion?.status === 'draft' && companion.is_unedited_conversion && (
        <div className="error-msg gap-below" role="note">
          Nobody has edited this automatic conversion, so it cannot be approved. Select Edit, correct it against the PDF, and save it.
        </div>
      )}
    </>
  );
}

/** The notes stored with the saved version: from its draft and from each approval. Only staff are sent them. */
function VersionNotes({ companion, preview }: Version) {
  const notes = companion?.review_notes;
  // A new conversion of the PDF is not the version the notes are about
  if (!notes?.length || !(preview.saved || preview.editing)) return null;
  return (
    <section className="gap-above small-text" aria-labelledby="pdf-version-notes-title">
      <h3 id="pdf-version-notes-title" className="subheading flush-top">Notes kept with this web version</h3>
      <p className="muted flush">Oldest first, each starting with the date it was added. Some may be about earlier text. Residents do not see these notes.</p>
      <ul className="note-list">{notes.map((note, i) => <li key={i}>{note}</li>)}</ul>
    </section>
  );
}

interface VersionButtonsProps {
  version: Version;
  busy: boolean;
  onShow: (version: Version) => void;
  onConvert: () => void;
  onUnpublish: () => void;
}

/** What can be done with the version on screen: edit, convert again or save it. */
function VersionButtons({ version: { companion, preview }, busy, onShow, onConvert, onUnpublish }: VersionButtonsProps) {
  const { leave } = useDialog();
  if (!preview.saved) {
    return (
      <>
        {companion && (
          <BusyButton className="btn sm" busy={busy} onClick={() => leave(() => onShow({ companion, preview: savedPreview(companion) }))}>
            Back to Saved Version
          </BusyButton>
        )}
        <BusyButton type="submit" form={DRAFT_FORM} className="btn sm primary" busy={busy}>
          {companion ? 'Replace Saved Version' : 'Save as Draft'}
        </BusyButton>
      </>
    );
  }
  const edit = () => onShow({
    companion,
    preview: {
      ...preview, saved: false, editing: true,
      language: companion?.language, source_sha256: companion?.repaired_source_sha256 || companion?.source_sha256, gaps: companion?.gaps,
    },
  });
  return (
    <>
      <button type="button" className="btn sm" onClick={edit}>Edit</button>
      <BusyButton className="btn sm" busy={busy} onClick={onConvert}>{busy ? 'Working…' : 'Convert the PDF Again'}</BusyButton>
      {(companion?.status === 'approved' || companion?.published_at) && (
        <BusyButton className="btn sm" busy={busy} onClick={onUnpublish}>Unpublish</BusyButton>
      )}
    </>
  );
}

/** The source PDF, once it was asked for. */
function useSourcePdf(item: AuditItem) {
  const showToast = useToast();
  const [url, setUrl] = useState('');
  useEffect(() => () => { if (url) URL.revokeObjectURL(url); }, [url]);
  const show = async () => {
    try {
      const res = await publicStream(`/api/pdf/audit/${item.source_type}/${item.source_id}/file`, { fallback: 'The source PDF could not be opened.' });
      setUrl(URL.createObjectURL(await res.blob()));
    } catch (err) {
      showToast((err as Error).message || 'The source PDF could not be opened.', 'error');
    }
  };
  return { url, show, hide: () => setUrl('') };
}

const canBeSigned = ({ companion, preview }: Version) => Boolean(preview.saved && companion
  && !['approved', 'stale'].includes(companion.status) && !companion.is_unedited_conversion);

interface StoredVersionProps {
  item: AuditItem;
  opened: Version;
  heading: (title?: string) => React.ReactNode;
}

/** The web version of a stored file: read it, edit it, and approve or unpublish it. */
export default function StoredVersion({ item, opened, heading }: StoredVersionProps) {
  const showToast = useToast();
  const [version, setVersion] = useState<Version>({ companion: opened.companion, preview: opened.preview });
  const [round, setRound] = useState(0);
  const [working, setWorking] = useState(false);
  const source = useSourcePdf(item);
  const { companion, preview } = version;

  const signOff = useSignOffForm({
    item,
    companion,
    round,
    onApproved: (approved) => setVersion({ companion: approved, preview }),
    showNewest: async () => {
      try {
        setVersion(await loadVersion(item));
      } catch (err) {
        showToast((err as Error).message || 'The saved web version could not be opened', 'error');
        return false;
      }
      setRound(round + 1);
      source.hide();
      return true;
    },
  });
  const showSaved = (saved: Companion) => {
    setVersion({ companion: saved, preview: savedPreview(saved) });
    checkAgain(signOff);
  };
  const draft = useDraftForm(item, version, showSaved);
  const html = useWatch({ control: draft.control, name: 'html_content' });

  const work = async (go: () => Promise<void>, fallback: string) => {
    setWorking(true);
    try {
      await go();
    } catch (err) {
      showToast((err as Error).message || fallback, 'error');
    } finally {
      setWorking(false);
    }
  };
  const convert = () => work(async () => {
    setVersion({ companion, preview: await convertStoredPdf(item) });
  }, 'The file could not be converted');
  const unpublish = async () => {
    if (!(await confirmAction({
      title: `Unpublish the web version of "${item.title}"?`,
      message: companion?.publication === 'web_only'
        ? 'Residents can no longer open the web version, and the PDF it replaced becomes public again. The web version stays here as a draft.'
        : 'Residents can no longer open the web version. The PDF stays public. The web version stays here as a draft.',
      confirmLabel: 'Unpublish',
    }))) return;
    await work(async () => {
      showSaved(await api<WebVersionOut>(`${versionUrl(item)}/unpublish`, { method: 'POST' }));
      showToast('The web version is no longer public', 'ok');
      await refresh('/api/pdf/audit');
    }, 'The web version could not be unpublished');
  };

  const busy = working || draft.busy || signOff.busy;
  const signable = canBeSigned(version);
  return (
    <PreviewCard wide={Boolean(source.url)}>
      <PreviewHeader title={heading(preview.title)} preview={preview} facts={<Facts item={item} companion={companion} />}>
        {!source.url && <button type="button" className="btn sm" onClick={source.show}>Show the PDF Beside It</button>}
        <VersionButtons version={version} busy={busy} onShow={setVersion} onConvert={convert} onUnpublish={unpublish} />
      </PreviewHeader>

      <StateNotices companion={companion} preview={preview} />
      <ConversionNotices preview={preview} />

      {!signable && <Unconverted gaps={preview.saved ? companion?.gaps : preview.gaps} />}
      {!preview.saved && preview.html && (
        <Form of={draft} id={DRAFT_FORM} noValidate>
          <Field label="Language of the document" hint="For example: en for English, es for Spanish. Screen readers use it to choose a voice." required>
            <input type="text" maxLength={24} {...draft.register('language')} />
          </Field>
          <WebVersionEditor value={html} onChange={(next) => draft.set('html_content', next)} />
        </Form>
      )}
      <PreviewPanes preview={preview} html={preview.saved ? preview.html : html} beside={source.url} />
      <VersionNotes companion={companion} preview={preview} />

      {signable && <SignOff form={signOff} item={item} gaps={companion?.gaps || []} busy={busy} />}
    </PreviewCard>
  );
}

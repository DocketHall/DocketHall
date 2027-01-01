import React from 'react';
import { fireEvent, goBack, goTo, render, screen } from '@testing-library/react';
import { useNavigate } from 'react-router';
import { beforeEach, describe, expect, it } from 'vitest';
import { SAVED, useOpenRecord, useTab } from '../address.js';
import Form from '../Form.jsx';
import { useAppForm } from '../form.js';
import { ConfirmDialogHost } from '../ConfirmDialog.jsx';

const TABS = ['repository', 'add', 'foia'];
const at = (address) => window.history.replaceState(null, '', address);

function Page() {
  const [tab, setTab] = useTab('records-repo', TABS, { ofRecord: 'add' });
  const [id, open] = useOpenRecord('records-repo');
  const navigate = useNavigate();
  return (
    <main>
      <p data-testid="shown">{`${tab} ${id ?? 'none'}`}</p>
      {TABS.map((t) => <button key={t} type="button" onClick={() => setTab(t)}>{t}</button>)}
      <button type="button" onClick={() => setTab('nowhere')}>nowhere</button>
      <button type="button" onClick={() => open(17)}>open 17</button>
      <button type="button" onClick={() => open(null)}>close</button>
      <button type="button" onClick={() => navigate('/app/agendas', { state: SAVED })}>saved</button>
      <button type="button" onClick={() => navigate('/app/records-repo?sort=name')}>sort</button>
      <TitleForm />
      <ConfirmDialogHost />
    </main>
  );
}
function TitleForm() {
  const form = useAppForm({ values: { title: '' }, send: async () => {} });
  return <Form of={form}><label>Title <input {...form.register('title')} /></label></Form>;
}
const press = (name) => fireEvent.click(screen.getByRole('button', { name }));
const shown = () => screen.getByTestId('shown').textContent;
const type = () => {
  fireEvent.input(screen.getByLabelText('Title'), { target: { value: 'Half done' } });
};

beforeEach(() => at('/app/records-repo'));

describe('a page', () => {
  it.each([
    ['/app/records-repo', 'repository none'], ['/app/records-repo/foia', 'foia none'], ['/app/records-repo/nonsense', 'repository none'],
    ['/app/records-repo/42', 'add 42'], ['/app/agendas/42', 'repository none'],
  ])('at %s shows %s', (address, expected) => {
    at(address);
    render(<Page />);
    expect(shown()).toBe(expected);
  });

  it('changes its address with its tab and its record, and keeps the query', () => {
    at('/app/records-repo?screen=x');
    render(<Page />);
    for (const [button, path] of [['add', '/add'], ['nowhere', '/add'], ['repository', ''], ['open 17', '/17'], ['close', '']]) {
      press(button);
      expect(window.location.pathname + window.location.search).toBe(`/app/records-repo${path}?screen=x`);
    }
  });

  it('goes back with Back, and follows a link', async () => {
    render(<Page />);
    press('foia');
    press('open 17');
    await goBack();
    expect(shown()).toBe('foia none');
    goTo('/app/records-repo/8');
    expect(shown()).toBe('add 8');
  });
});

describe('a move away from something half typed', () => {
  const question = () => screen.queryByRole('dialog', { name: 'Leave without saving?' });

  it('waits for the answer, for a link', async () => {
    render(<Page />);
    type();
    press('foia');
    expect(await screen.findByRole('dialog', { name: 'Leave without saving?' })).toBeInTheDocument();
    expect(shown()).toBe('repository none');
    press('Keep editing');
    await screen.findByText('repository none');
    expect(screen.getByLabelText('Title')).toHaveValue('Half done');
    press('foia');
    fireEvent.click(await screen.findByRole('button', { name: 'Discard changes' }));
    expect(await screen.findByText('foia none')).toBeInTheDocument();
  });

  it('waits for the answer, for Back, and leaves Forward as it was', async () => {
    render(<Page />);
    press('foia');
    type();
    const entries = window.history.length;
    await goBack();
    expect(await screen.findByRole('dialog', { name: 'Leave without saving?' })).toBeInTheDocument();
    expect(shown()).toBe('foia none');
    expect(window.history.length).toBe(entries);
    press('Discard changes');
    expect(await screen.findByText('repository none')).toBeInTheDocument();
  });

  it.each(['saved', 'sort'])('asks nothing when nothing is lost: %s', (button) => {
    render(<Page />);
    type();
    press(button);
    expect(question()).toBeNull();
    expect(window.location.href).toMatch(button === 'saved' ? /\/app\/agendas$/ : /sort=name$/);
  });
});

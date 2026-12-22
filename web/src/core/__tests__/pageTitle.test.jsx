import { render } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { setSectionTitle, usePageTitle } from '../pageTitle.js';

function View({ title }) {
  usePageTitle(title);
  return null;
}

describe('page title', () => {
  it('does not repeat a tab name that matches the section', () => {
    setSectionTitle('Work Orders', 'Oakdale');
    render(<View title="Work Orders" />);
    expect(document.title).toBe('Work Orders — Oakdale');
  });

  it('keeps a record name that differs from the section', () => {
    setSectionTitle('Complaint Queue', 'Oakdale');
    render(<View title="CMP-1" />);
    expect(document.title).toBe('CMP-1 — Complaint Queue — Oakdale');
  });
});

import React, { useState } from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it } from 'vitest';
import { useKeepFocus } from '../shared/useKeepFocus.js';


describe('useKeepFocus', () => {
  beforeEach(() => {
    localStorage.clear();
    // jsdom has no canvas.
    HTMLCanvasElement.prototype.getContext = () => new Proxy({}, { get: () => () => {}, set: () => true });
    HTMLCanvasElement.prototype.toDataURL = () => 'data:image/png;base64,AA==';
  });

  it('moves focus to the section heading when the focused row is removed', async () => {
    function List() {
      const ref = useKeepFocus();
      const [rows, setRows] = useState(['one']);
      return (
        <section ref={ref}>
          <h2>Rows</h2>
          <ul>{rows.map((r) => <li key={r}><button type="button" onClick={() => setRows([])}>Delete {r}</button></li>)}</ul>
        </section>
      );
    }
    render(<List />);
    const button = screen.getByRole('button', { name: 'Delete one' });
    button.focus();
    fireEvent.click(button);
    await waitFor(() => expect(screen.getByRole('heading', { name: 'Rows' })).toHaveFocus());
  });
});

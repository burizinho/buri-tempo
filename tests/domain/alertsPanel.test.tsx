import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { AlertsPanel } from '../../src/features/alerts/AlertsPanel.tsx';

const EVALUATION = {
  evaluatedAtUtc: '2026-06-02T12:00:00Z',
  transport: 'dry_run',
  createdCount: 0,
  deduplicatedCount: 0,
  suppressedQuietCount: 0,
  items: [],
};

function stubApi(stalePointIds: string[]) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: RequestInfo | URL) => {
      const body = String(input).includes('/alerts/evaluate')
        ? { ...EVALUATION, stalePointIds }
        : { items: [] };
      return new Response(JSON.stringify(body), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      });
    }),
  );
}

async function evaluate() {
  render(<AlertsPanel pointId="buri-sede" onSelectPoint={() => {}} />);
  fireEvent.click(await screen.findByRole('button', { name: /avaliar/i }));
}

describe('AlertsPanel', () => {
  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  it('informa que os avisos não foram avaliados quando a previsão está antiga', async () => {
    stubApi(['buri-sede']);
    await evaluate();
    expect(await screen.findByText(/avisos não avaliados/i)).toBeTruthy();
    expect(screen.queryByText(/Avaliação dry_run concluída/i)).toBeNull();
  });

  it('mostra o resumo quando a previsão é recente', async () => {
    stubApi([]);
    await evaluate();
    expect(await screen.findByText(/Avaliação dry_run concluída/i)).toBeTruthy();
  });
});

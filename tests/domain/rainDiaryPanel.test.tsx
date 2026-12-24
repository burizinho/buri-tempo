import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { RainDiaryPanel } from '../../src/features/rainDiary/RainDiaryPanel.tsx';

const FORECAST = { ecmwf_ifs: 10, gfs_global: 14.5, icon_global: 8, gem_global: 20, median: 12.3 };
const READING = {
  date: '2026-06-02',
  mm: 12.5,
  revision: 1,
  updatedAtUtc: '2026-06-02T12:00:00Z',
  periodStartUtc: '2026-06-01T10:00:00Z',
  periodEndUtc: '2026-06-02T10:00:00Z',
  forecastMm: FORECAST,
};

function diary(overrides: Record<string, unknown> = {}, items: unknown[] = [READING]) {
  return {
    pointId: 'buri-sede',
    items,
    comparison: {
      comparedDays: 1,
      minDays: 20,
      rainDayMm: 1,
      status: 'amostra_insuficiente',
      bestModel: null,
      items: [{ model: 'gfs_global', mae: 2, bias: 2, rainDaysRight: 1, falseAlarms: 0, misses: 0 }],
      ...overrides,
    },
  };
}

function renderPanel(body: unknown) {
  const posts: unknown[] = [];
  vi.stubGlobal(
    'fetch',
    vi.fn(async (_url: RequestInfo | URL, init?: RequestInit) => {
      if (init?.method === 'POST') posts.push(JSON.parse(String(init.body)));
      return new Response(JSON.stringify(body), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      });
    }),
  );
  render(<RainDiaryPanel pointId="buri-sede" onSelectPoint={() => {}} />);
  return posts;
}

async function save(mm: string) {
  fireEvent.change(await screen.findByLabelText(/Data da leitura/i), { target: { value: '2026-06-02' } });
  fireEvent.change(screen.getByLabelText(/Chuva \(mm\)/i), { target: { value: mm } });
  fireEvent.click(screen.getByRole('button', { name: /Salvar leitura/i }));
}

describe('RainDiaryPanel', () => {
  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  it('envia a leitura digitada com vírgula', async () => {
    const posts = renderPanel(diary());
    await save('12,5');
    await waitFor(() => expect(posts).toEqual([{ pointId: 'buri-sede', date: '2026-06-02', mm: 12.5 }]));
    expect(await screen.findByText(/Leitura salva/i)).toBeTruthy();
  });

  it.each(['', 'abc', '-1', '1.234,5'])('não envia valor inválido: "%s"', async (value) => {
    const posts = renderPanel(diary());
    await save(value);
    expect(await screen.findByRole('alert')).toBeTruthy();
    expect(posts).toEqual([]);
  });

  it('não aponta vencedor com poucos dias', async () => {
    renderPanel(diary());
    expect(await screen.findByText(/1 de 20 dias/i)).toBeTruthy();
    expect(screen.queryByText(/mais acerta/i)).toBeNull();
  });

  it('aponta o melhor modelo quando há dias suficientes', async () => {
    renderPanel(diary({ comparedDays: 20, status: 'ok', bestModel: 'gfs_global' }));
    expect((await screen.findByText(/mais acerta/i)).textContent).toContain('GFS');
  });

  it('mostra dia sem previsão em vez de zero', async () => {
    const none = Object.fromEntries(Object.keys(FORECAST).map((k) => [k, null]));
    renderPanel(diary({ comparedDays: 0, items: [] }, [{ ...READING, forecastMm: none }]));
    expect(await screen.findByText(/Sem previsão completa/i)).toBeTruthy();
  });
});

import { getCorpusOverview } from './corpusOverview.js';

export const PAGE_SIZE = 5;
export const DEFAULT_FILTERS = { q: '', days: '', from: '', to: '', source: '', topic: '', department: '', page: 1 };
const apiBase = import.meta.env.VITE_API_BASE_URL?.trim().replace(/\/+$/, '');
let corpusRequest;
let expiresAt = 0;

export async function getOverview(filters, signal) {
  if (!apiBase) {
    if (!corpusRequest || Date.now() >= expiresAt) {
      expiresAt = Date.now() + 60_000;
      corpusRequest = fetch(import.meta.env.BASE_URL + 'datos/noticias.json', { cache: 'no-cache' })
        .then(response => {
          if (!response.ok) throw new Error('El corpus de noticias todavía no está disponible.');
          return response.json();
        })
        .then(corpus => {
          if (corpus.schemaVersion !== 1 || !Array.isArray(corpus.articles)) {
            throw new Error('El corpus de noticias tiene un formato inesperado.');
          }
          return corpus;
        })
        .catch(error => {
          corpusRequest = undefined;
          throw error;
        });
    }
    const corpus = await corpusRequest;
    if (signal?.aborted) throw new DOMException('Solicitud cancelada', 'AbortError');
    return getCorpusOverview(corpus, filters, PAGE_SIZE);
  }

  const params = new URLSearchParams({ page: String(filters.page), limit: String(PAGE_SIZE) });
  for (const [key, value] of Object.entries(filters)) {
    if (key !== 'page' && value.trim()) params.set(key, value.trim());
  }
  const response = await fetch(apiBase + '/v1/overview?' + params, {
    headers: { Accept: 'application/json' },
    signal,
  });
  if (!response.ok) throw new Error('No se pudo consultar la cobertura.');
  return response.json();
}

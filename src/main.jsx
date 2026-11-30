import { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { ArrowUp, AudioLines, CalendarDays } from 'lucide-react';
import '@fontsource-variable/dm-sans';
import '@fontsource-variable/newsreader';
import { Filters } from './components/Filters.jsx';
import { News } from './components/News.jsx';
import { Analytics } from './components/Analytics.jsx';
import { DEFAULT_FILTERS, getOverview, PAGE_SIZE } from './data/observatory.js';
import { formatWindow } from './format.js';
import './styles.css';

const emptyFacets = { sources: [], topics: [] };

function App() {
  const [filters, setFilters] = useState(DEFAULT_FILTERS);
  const [snapshot, setSnapshot] = useState(null);
  const [error, setError] = useState('');
  const [retry, setRetry] = useState(0);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError('');
    const timer = window.setTimeout(async () => {
      try {
        const data = await getOverview(filters, controller.signal);
        if (!controller.signal.aborted) setSnapshot({ data, page: filters.page });
      } catch {
        if (!controller.signal.aborted) setError('No se pudo cargar la cobertura. Vuelve a intentarlo.');
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }, 150);

    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [filters, retry]);

  const overview = snapshot?.data;
  function updateFilter(key, value) {
    setFilters(current => ({ ...current, [key]: value, page: 1 }));
  }

  function updatePeriod({ days = '', from = '', to = '' }) {
    setFilters(current => ({ ...current, days, from, to, page: 1 }));
  }

  return (
    <>
      <a className="skip-link" href="#contenido">Ir al contenido</a>
      <header className="masthead" id="inicio">
        <div className="masthead-band">
          <div className="shell masthead-utility">
            <span>Observatorio de medios</span>
          </div>
        </div>
        <div className="shell masthead-inner">
          <div>
            <h1 className="wordmark">
              <span className="wordmark-icon"><AudioLines size={26} strokeWidth={1.8} aria-hidden="true" /></span>
              <span>Pulso de Bolivia</span>
            </h1>
          </div>
          {overview?.window && (
            <aside className="period" aria-label="Período disponible en el corpus">
              <CalendarDays size={20} strokeWidth={1.7} aria-hidden="true" />
              <div className="period-label">Período del corpus</div>
              <div className="period-value">{formatWindow(overview.window)}</div>
            </aside>
          )}
        </div>
      </header>

      <main className="shell" id="contenido">
        <Filters filters={filters} facets={overview?.facets ?? emptyFacets} onChange={updateFilter} onPeriodChange={updatePeriod}
          onClear={() => setFilters(DEFAULT_FILTERS)} />

        {error && <div className="load-message" role="alert">
          {error} <button type="button" onClick={() => setRetry(value => value + 1)}>Reintentar</button>
        </div>}
        {!overview && loading && <p className="load-message" role="status">Cargando cobertura…</p>}
        {overview && !error && (
          <div className="workspace" aria-busy={loading}>
            <Analytics analytics={overview.analytics} total={overview.total}
              onTopic={topic => updateFilter('topic', topic)} onTerm={term => updateFilter('q', term)} />
            <News articles={overview.articles} total={overview.total} page={snapshot.page} pageSize={PAGE_SIZE}
              onPage={page => setFilters(current => ({ ...current, page }))} />
          </div>
        )}
      </main>
      <footer className="shell footer">
        <span>Pulso de Bolivia</span>
        <span>Observatorio de prensa digital</span>
        <a href="#inicio">Volver arriba <ArrowUp size={15} aria-hidden="true" /></a>
      </footer>
    </>
  );
}

createRoot(document.getElementById('root')).render(<App />);

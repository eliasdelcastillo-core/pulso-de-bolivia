import { ArrowUpRight, ChevronLeft, ChevronRight, Newspaper } from 'lucide-react';
import { formatDate, formatNumber } from '../format.js';

function originalStoryUrl(value) {
  if (!value || typeof value !== 'string') return null;
  try {
    const url = new URL(value);
    return url.protocol === 'https:' || url.protocol === 'http:' ? url.href : null;
  } catch {
    return null;
  }
}

function NewsRow({ story }) {
  const url = originalStoryUrl(story.url);
  return (
    <li className="news-row">
      <h3>
        {url ? (
          <a className="news-link" href={url}>
            {story.title}<ArrowUpRight size={15} aria-hidden="true" />
          </a>
        ) : story.title}
      </h3>
      <div className="news-meta">
        <span>{story.source}</span>
        <time dateTime={story.publishedAt}>{formatDate(story.publishedAt)}</time>
      </div>
    </li>
  );
}

export function News({ articles, total, page, pageSize, onPage }) {
  const pageCount = Math.ceil(total / pageSize);
  const countLabel = formatNumber(total) + (total === 1 ? ' publicación' : ' publicaciones');

  return (
    <section className="news-module" id="noticias" aria-labelledby="news-heading">
      <div className="module-header">
        <h2 id="news-heading">Noticias</h2>
        <span className="module-meta" aria-live="polite">{countLabel}</span>
      </div>
      <div className="module-divider" />
      {total > 0 ? (
        <>
          <ul className="news-list">
            {articles.map(story => <NewsRow key={story.id} story={story} />)}
          </ul>
          {pageCount > 1 && (
            <nav className="pagination" aria-label="Páginas de noticias">
              <button type="button" className="icon-button" aria-label="Página anterior" disabled={page <= 1}
                onClick={() => onPage(page - 1)}><ChevronLeft size={19} aria-hidden="true" /></button>
              <span>Página {page} de {pageCount}</span>
              <button type="button" className="icon-button" aria-label="Página siguiente" disabled={page >= pageCount}
                onClick={() => onPage(page + 1)}><ChevronRight size={19} aria-hidden="true" /></button>
            </nav>
          )}
        </>
      ) : (
        <div className="empty">
          <Newspaper size={28} strokeWidth={1.4} aria-hidden="true" />
          <h3>Sin noticias para estos filtros</h3>
          <p>Prueba otra búsqueda o amplía la selección.</p>
        </div>
      )}
    </section>
  );
}

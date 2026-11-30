import { useRef, useState } from 'react';
import { BarChart3, ChartNoAxesCombined, Compass, Focus, MapPin, MessageCircle, Network, Quote } from 'lucide-react';
import { compareTopics, sumPolarity } from '../data/analysisPeriods.js';
import { DEPARTMENTS } from '../data/departments.js';
import { formatNumber, formatPointChange, formatWindow } from '../format.js';
import { CoverageTrend, MeasureSelect, PolarityChart, RankedList, SentimentTrend } from './AnalyticsCharts.jsx';

function AgendaChanges({ daily, topics }) {
  const changes = compareTopics(daily, topics);
  if (!changes) {
    return (
      <section className="analysis-card">
        <h4>Cambios en la agenda</h4>
        <p className="no-measure">Se necesitan publicaciones en dos períodos consecutivos comparables.</p>
      </section>
    );
  }

  const groups = [
    { title: 'Temas emergentes', items: changes.emerging, empty: 'Ningún tema nuevo en el período reciente.' },
    { title: 'Temas que pierden relevancia', items: changes.declining, empty: 'Ningún tema perdió participación.' },
  ];
  return (
    <section className="analysis-card">
      <h4>Cambios en la agenda</h4>
      <p className="chart-note">
        {formatWindow(changes.previous)} frente a {formatWindow(changes.latest)}.
        {' '}El cambio mide la participación en la cobertura en puntos porcentuales (pp).
      </p>
      <div className="analysis-grid agenda-changes">
        {groups.map(({ title, items, empty }, index) => (
          <div key={title}>
            <h5>{title}</h5>
            {items.length > 0 ? (
              <ul className="change-list">
                {items.map(({ label, before, now, delta }) => (
                  <li key={label}>
                    <span>{label}<small>{formatNumber(before)} → {formatNumber(now)} publicaciones</small></span>
                    <strong data-direction={index === 0 ? 'up' : 'down'}>{formatPointChange(delta)}</strong>
                  </li>
                ))}
              </ul>
            ) : <p className="no-measure">{empty}</p>}
          </div>
        ))}
      </div>
    </section>
  );
}

function Volume({ analytics }) {
  return <CoverageTrend daily={analytics.daily} topics={analytics.topics} />;
}

function Agenda({ analytics, onTopic, onTerm }) {
  return (
    <>
      <div className="analysis-grid">
        <RankedList title="Temas más cubiertos" items={analytics.topics} onSelect={onTopic} />
        <RankedList title="Términos frecuentes" items={analytics.terms} onSelect={onTerm} accent />
      </div>
      <AgendaChanges daily={analytics.daily} topics={analytics.topics} />
      <CoverageTrend daily={analytics.daily} topics={analytics.topics} thematic />
    </>
  );
}

function ActorMatrix({ actors, topics }) {
  const maximum = actors.reduce((max, actor) => actor.topics.reduce((highest, { count }) =>
    Math.max(highest, count), max), 1);
  return (
    <section className="analysis-card">
      <h4>Matriz de actores y temas</h4>
      <p className="chart-note">Cada celda cuenta las publicaciones de un tema en las que se menciona al actor.</p>
      <div className="table-scroll matrix-scroll" tabIndex={0} role="region" aria-label="Matriz de actores y temas">
        <table className="analysis-table actor-matrix">
          <thead>
            <tr><th scope="col">Actor</th>{topics.map(({ label }) => <th scope="col" key={label}>{label}</th>)}</tr>
          </thead>
          <tbody>
            {actors.map(actor => {
              const counts = new Map(actor.topics.map(({ label, count }) => [label, count]));
              return (
                <tr key={actor.id}>
                  <th scope="row">{actor.label}</th>
                  {topics.map(({ label }) => {
                    const count = counts.get(label) ?? 0;
                    return <td key={label} style={{ '--heat': count ? (15 + 55 * count / maximum) + '%' : '0%' }}>{formatNumber(count)}</td>;
                  })}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function NoData() {
  return <p className="analysis-card no-data">No hay datos de esta dimensión para los filtros seleccionados.</p>;
}

function Actors({ analytics }) {
  const [selection, setSelection] = useState('');
  const { mentions, cooccurrences } = analytics.actors ?? {};
  if (!mentions?.length) return <NoData />;

  const types = [...new Set(mentions.map(({ type }) => type))].sort((a, b) => a.localeCompare(b, 'es'));
  const type = types.includes(selection) ? selection : '';
  const actors = type ? mentions.filter(actor => actor.type === type) : mentions;
  const names = new Map(actors.map(actor => [actor.id, actor.label]));
  const pairs = cooccurrences.filter(({ actors: ids }) => ids.every(id => names.has(id)))
    .map(({ actors: ids, count }) => ({
      id: ids.join('/'),
      label: ids.map(id => names.get(id)).join(' + '),
      count,
    }));

  return (
    <>
      <MeasureSelect label="Tipo de actor" value={type} onChange={setSelection}
        options={[{ value: '', label: 'Todos los tipos' }, ...types.map(label => ({ value: label, label }))]} />
      <div className="analysis-grid">
        <RankedList title="Publicaciones que mencionan al actor" items={actors} />
        <RankedList title="Coocurrencias en la misma nota" items={pairs} accent />
      </div>
      <ActorMatrix actors={actors} topics={analytics.topics} />
    </>
  );
}

function Territory({ analytics, total }) {
  if (!analytics.territory) return <NoData />;
  const counts = new Map(analytics.territory.map(({ label, count }) => [label, count]));
  const departments = DEPARTMENTS.map(label => ({ label, count: counts.get(label) ?? 0 }))
    .sort((a, b) => b.count - a.count);
  const national = counts.get('Nacional') ?? 0;
  const unknown = total - national - departments.reduce((sum, department) => sum + department.count, 0);

  return (
    <>
      <RankedList title="Publicaciones por departamento" items={departments} denominator={total} />
      {national > 0 && <p className="chart-note">
        {formatNumber(national)} {national === 1 ? 'publicación de alcance nacional' : 'publicaciones de alcance nacional'}.
      </p>}
      {unknown > 0 && <p className="chart-note">
        {formatNumber(unknown)} {unknown === 1 ? 'publicación' : 'publicaciones'} sin departamento identificado.
      </p>}
    </>
  );
}

function Sentiment({ analytics, total }) {
  if (!analytics.sentiment) return <NoData />;
  const { counts, emotions } = analytics.sentiment;
  const classified = sumPolarity(counts);
  return (
    <>
      <div className="analysis-grid">
        <section className="analysis-card">
          <h4>Polaridad del texto</h4>
          <p className="chart-note">{formatNumber(classified)} de {formatNumber(total)} publicaciones con tono clasificado.</p>
          <p className="chart-note">La clasificación automática requiere expresiones valorativas explícitas.</p>
          <PolarityChart counts={counts} />
        </section>
        <RankedList title="Emociones predominantes" items={emotions} accent />
      </div>
      <SentimentTrend daily={analytics.daily} />
    </>
  );
}

function Position({ analytics, total }) {
  const [selection, setSelection] = useState(() => analytics.positions?.find(({ counts }) => sumPolarity(counts) > 0)?.id ?? '');
  if (!analytics.positions?.length) return <NoData />;
  const targets = analytics.positions;
  const target = targets.find(({ id }) => id === selection) ?? targets[0];
  const assessed = sumPolarity(target.counts);
  return (
    <section className="analysis-card">
      <MeasureSelect label="Actor, institución o decisión" value={target.id} onChange={setSelection}
        options={targets.map(({ id, label, type }) => ({ value: id, label: label + ' · ' + type }))} />
      <h4 className="target-heading">Posición frente a {target.label}</h4>
      <p className="chart-note">
        {formatNumber(assessed)} de {formatNumber(total)} publicaciones con posición evaluada para este referente.
      </p>
      <p className="chart-note">Se cuentan posturas explícitas del autor en columnas y editoriales.</p>
      {assessed > 0 ? <PolarityChart counts={target.counts} stance /> : (
        <p className="no-measure">Sin posicionamientos evaluados para la selección actual.</p>
      )}
    </section>
  );
}

function Framing({ analytics, total }) {
  const [selection, setSelection] = useState('');
  if (!analytics.framing?.frames.length) return <NoData />;
  const { assessed, frames } = analytics.framing;
  const frame = frames.find(({ label }) => selection === label) ?? frames[0];
  return (
    <>
      <p className="chart-note">
        {formatNumber(assessed)} de {formatNumber(total)} publicaciones con encuadres identificados.
        {' '}Una nota puede tener más de un encuadre.
      </p>
      <RankedList title="Encuadres más frecuentes" items={frames} denominator={assessed} onSelect={setSelection} />
      <MeasureSelect label="Encuadre del análisis" value={frame.label} onChange={setSelection}
        options={frames.map(({ label }) => ({ value: label, label }))} />
      <RankedList title={'Temas con el encuadre «' + frame.label + '»'} items={frame.topics} accent />
    </>
  );
}

const dimensions = [
  { id: 'volumen', tab: 'Volumen', title: 'Volumen de cobertura', icon: BarChart3, View: Volume,
    description: 'Mide cuántas publicaciones recibe cada tema y cuándo se concentra su cobertura.' },
  { id: 'agenda', tab: 'Agenda', title: 'Agenda mediática', icon: ChartNoAxesCombined, View: Agenda,
    description: 'Identifica los temas dominantes y los cambios en su participación en la cobertura.' },
  { id: 'actores', tab: 'Actores', title: 'Análisis de actores', icon: Network, View: Actors,
    description: 'Explora quién aparece en las noticias, con qué otros actores y en qué temas.' },
  { id: 'territorio', tab: 'Territorio', title: 'Análisis territorial', icon: MapPin, View: Territory,
    description: 'Consulta cómo se distribuye la cobertura según el departamento principal de los acontecimientos.' },
  { id: 'sentimiento', tab: 'Sentimiento', title: 'Análisis de sentimiento', icon: MessageCircle, View: Sentiment,
    description: 'Examina la polaridad general de las publicaciones, las emociones y cómo cambia el tono informativo.' },
  { id: 'posicionamiento', tab: 'Posicionamiento', title: 'Análisis de posicionamiento', icon: Focus, View: Position,
    description: 'Examina la posición que expresa cada publicación frente al referente seleccionado.' },
  { id: 'encuadres', tab: 'Narrativas y encuadres', title: 'Análisis de narrativas y encuadres', icon: Quote, View: Framing,
    description: 'Identifica qué aspectos destacan las publicaciones al presentar los acontecimientos.' },
];

export function Analytics({ analytics, total, onTopic, onTerm }) {
  const [active, setActive] = useState(0);
  const tabs = useRef(null);
  const metrics = [
    { label: 'Publicaciones', value: total },
    { label: 'Medios', value: analytics.sourceCount },
    { label: 'Temas', value: analytics.topicCount },
  ];

  function moveTab(event) {
    const last = dimensions.length - 1;
    let next;
    switch (event.key) {
      case 'ArrowRight': next = (active + 1) % dimensions.length; break;
      case 'ArrowLeft': next = (active + last) % dimensions.length; break;
      case 'Home': next = 0; break;
      case 'End': next = last; break;
      default: return;
    }
    event.preventDefault();
    setActive(next);
    tabs.current.children[next].focus();
  }

  return (
    <section className="analytics-module" id="analitica" aria-labelledby="analytics-heading">
      <div className="module-header">
        <h2 id="analytics-heading">Analítica</h2>
        <span className="module-meta"><Compass size={15} aria-hidden="true" /> Minería de texto</span>
      </div>
      <div className="module-divider" />
      <dl className="metrics">
        {metrics.map(({ label, value }) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{formatNumber(value)}</dd>
          </div>
        ))}
      </dl>
      <div className="analysis-tabs" role="tablist" aria-label="Dimensiones analíticas" ref={tabs} onKeyDown={moveTab}>
        {dimensions.map(({ id, tab, icon: Icon }, index) => (
          <button type="button" role="tab" key={id} id={'tab-' + id} aria-controls={'panel-' + id}
            aria-selected={active === index} tabIndex={active === index ? 0 : -1} onClick={() => setActive(index)}>
            <Icon size={16} aria-hidden="true" />{tab}
          </button>
        ))}
      </div>
      {dimensions.map(({ id, title, description, View }, index) => (
        <section className="analysis-panel" role="tabpanel" key={id} id={'panel-' + id}
          aria-labelledby={'tab-' + id} tabIndex={0} hidden={active !== index}>
          {active === index && (
            <>
              <header className="analysis-heading">
                <h3>{title}</h3>
                <p>{description}</p>
              </header>
              <View analytics={analytics} total={total} onTopic={onTopic} onTerm={onTerm} />
            </>
          )}
        </section>
      ))}
    </section>
  );
}

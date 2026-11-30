import { useState } from 'react';
import { ChevronDown } from 'lucide-react';
import { formatDate, formatMonth, formatNumber, formatPercent, formatWindow } from '../format.js';
import { emptyPolarity, groupPeriods, POLARITY, sumPolarity, topicCount } from '../data/analysisPeriods.js';

const units = [
  { value: 'day', label: 'Día' },
  { value: 'week', label: 'Semana' },
  { value: 'month', label: 'Mes' },
];

const toneLabels = { positive: 'Positivo', neutral: 'Neutral', negative: 'Negativo' };
const stanceLabels = { positive: 'Positivo (favorable)', neutral: 'Neutral', negative: 'Negativo (desfavorable)' };

export function MeasureSelect({ label, value, options, onChange }) {
  return (
    <label className="field measure-select">
      <span>{label}</span>
      <span className="select-control">
        <select value={value} onChange={event => onChange(event.target.value)}>
          {options.map(option => <option key={option.value} value={option.value}>{option.label}</option>)}
        </select>
        <ChevronDown size={15} aria-hidden="true" />
      </span>
    </label>
  );
}

export function RankedList({ title, items, onSelect, accent = false, denominator }) {
  const max = items[0]?.count || 1;
  return (
    <section className={accent ? 'analysis-card ranked-card ranked-accent' : 'analysis-card ranked-card'}>
      <h4>{title}</h4>
      {items.length ? (
        <ul>
          {items.map(({ id, label, type, count }) => {
            const row = (
              <>
                <span>{label}{type && <small className="ranked-type">{type}</small>}</span>
                <span className="ranked-value">
                  {formatNumber(count)}
                  {denominator > 0 && <small>{formatPercent(count / denominator)}</small>}
                </span>
              </>
            );
            return (
              <li key={id ?? label}>
                {onSelect ? (
                  <button type="button" className="ranked-label" onClick={() => onSelect(id ?? label)}>{row}</button>
                ) : <div className="ranked-label">{row}</div>}
                <div className="ranked-track" aria-hidden="true">
                  <span style={{ width: (count / (denominator || max)) * 100 + '%' }} />
                </div>
              </li>
            );
          })}
        </ul>
      ) : <p className="no-measure">Sin registros en esta selección.</p>}
    </section>
  );
}

function Units({ unit, onChange }) {
  return (
    <div className="period-switch" role="group" aria-label="Agrupar por">
      {units.map(({ value, label }) => (
        <button type="button" key={value} aria-pressed={unit === value} onClick={() => onChange(value)}>{label}</button>
      ))}
    </div>
  );
}

function ChartColumns({ series, unit, label, children }) {
  const step = Math.ceil((series.length - 1) / 5);
  return (
    <div className="chart-scroll" tabIndex={0} role="region" aria-label={label}>
      <div className="trend-columns" style={{ '--bucket-count': series.length }} aria-hidden="true">
        {series.map((period, index) => {
          const lastIndex = series.length - 1;
          const showLabel = index === 0 || index === lastIndex || (index % step === 0 && index + step <= lastIndex);
          return (
            <div className="trend-column" key={period.key}>
              {children(period)}
              {showLabel && (
                <span className="trend-date">
                  {unit === 'month' ? formatMonth(period.key) : formatDate(period.from)}
                </span>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}

function ChartTable({ series, columns }) {
  return (
    <details className="chart-data">
      <summary>Ver datos del gráfico</summary>
      <div className="table-scroll" tabIndex={0} role="region" aria-label="Datos del gráfico">
        <table className="analysis-table">
          <thead>
            <tr><th scope="col">Período</th>{columns.map(({ label }) => <th scope="col" key={label}>{label}</th>)}</tr>
          </thead>
          <tbody>
            {series.map(period => (
              <tr key={period.key}>
                <th scope="row">{formatWindow(period)}</th>
                {columns.map(({ label, getValue }) => <td key={label}>{getValue(period)}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}

export function CoverageTrend({ daily, topics, thematic = false }) {
  const [unit, setUnit] = useState(thematic ? 'week' : 'day');
  const [selection, setSelection] = useState('');
  const topic = topics.some(({ label }) => label === selection) ? selection : thematic ? topics[0]?.label ?? '' : '';
  const hasTopicSeries = daily.length > 0 && daily.every(day => day.topics);
  if (thematic && !hasTopicSeries) return null;

  const series = groupPeriods(daily, unit, days => days.reduce((sum, day) => sum +
    (topic && hasTopicSeries ? topicCount(day, topic) : day.count), 0));
  const peak = series.reduce((highest, period) => Math.max(highest, period.value), 0);
  const peakPeriods = series.filter(period => peak > 0 && period.value === peak);
  const tick = Math.max(1, Math.ceil(peak / 4));
  const max = tick * 4;
  const title = thematic ? 'Evolución temática' : 'Evolución de la cobertura informativa';
  const topicOptions = topics.map(({ label }) => ({ value: label, label }));
  if (!thematic) topicOptions.unshift({ value: '', label: 'Todos los temas' });

  return (
    <figure className="analysis-card trend-card">
      <figcaption className="chart-heading">
        <h4>{title}</h4>
        <Units unit={unit} onChange={setUnit} />
      </figcaption>
      {hasTopicSeries && topics.length > 0 && (
        <MeasureSelect label="Tema del gráfico" options={topicOptions} value={topic} onChange={setSelection} />
      )}
      {series.length > 0 ? (
        <>
          <div className="trend-plot">
            <div className="trend-axis" aria-hidden="true">
              {[max, tick * 3, tick * 2, tick, 0].map(value => <span key={value}>{formatNumber(value)}</span>)}
            </div>
            <ChartColumns series={series} unit={unit} label={title}>
              {period => (
                <span className={period.value === peak && peak > 0 ? 'trend-bar peak' : 'trend-bar'}
                  title={formatWindow(period) + ' · ' + formatNumber(period.value) + ' publicaciones'}
                  style={{ height: (period.value / max) * 100 + '%' }} />
              )}
            </ChartColumns>
          </div>
          {peakPeriods.length > 0 && (
            <p className="chart-insight">
              <strong>Máximo de {formatNumber(peak)} {peak === 1 ? 'publicación' : 'publicaciones'}</strong>
              {' · '}{formatWindow(peakPeriods[0])}
              {peakPeriods.length > 1 && (' y ' + (peakPeriods.length - 1) + (peakPeriods.length === 2 ? ' período más' : ' períodos más'))}
            </p>
          )}
          {!peak && <p className="no-measure">Sin publicaciones en el período seleccionado.</p>}
          <ChartTable series={series} columns={[{ label: 'Publicaciones', getValue: period => formatNumber(period.value) }]} />
        </>
      ) : <p className="no-measure">No hay fechas para graficar.</p>}
    </figure>
  );
}

export function PolarityChart({ counts, stance = false }) {
  const total = sumPolarity(counts);
  const labels = stance ? stanceLabels : toneLabels;
  return (
    <ul className="polarity-list">
      {POLARITY.map(polarity => {
        const count = counts[polarity];
        const share = total ? count / total : 0;
        return (
          <li key={polarity}>
            <div className="polarity-label">
              <span><i className="polarity-dot" data-polarity={polarity} aria-hidden="true" />{labels[polarity]}</span>
              <span>{formatNumber(count)}{total > 0 && <small>{formatPercent(share)}</small>}</span>
            </div>
            <div className="polarity-track" aria-hidden="true">
              <span data-polarity={polarity} style={{ width: share * 100 + '%' }} />
            </div>
          </li>
        );
      })}
    </ul>
  );
}

export function SentimentTrend({ daily }) {
  const [unit, setUnit] = useState('week');
  if (!daily.length || !daily.every(day => day.sentiment)) return null;
  const series = groupPeriods(daily, unit, days => {
    const counts = emptyPolarity();
    for (const day of days) {
      for (const polarity of POLARITY) counts[polarity] += day.sentiment[polarity];
    }
    return counts;
  });
  if (!series.some(period => sumPolarity(period.value))) return null;

  return (
    <figure className="analysis-card trend-card">
      <figcaption className="chart-heading">
        <h4>Evolución del tono informativo</h4>
        <Units unit={unit} onChange={setUnit} />
      </figcaption>
      <ul className="chart-legend">
        {POLARITY.map(polarity => (
          <li key={polarity}><i className="polarity-dot" data-polarity={polarity} aria-hidden="true" />{toneLabels[polarity]}</li>
        ))}
      </ul>
      <div className="trend-plot">
        <div className="trend-axis" aria-hidden="true">
          {[1, 0.75, 0.5, 0.25, 0].map(value => <span key={value}>{formatPercent(value)}</span>)}
        </div>
        <ChartColumns series={series} unit={unit} label="Evolución del tono informativo">
          {period => {
            const total = sumPolarity(period.value);
            return (
              <div className="stacked-bar"
                title={formatWindow(period) + ' · ' + POLARITY.map(polarity => toneLabels[polarity] + ' ' + period.value[polarity]).join(' · ')}>
                {total > 0 && POLARITY.map(polarity => (
                  <span key={polarity} data-polarity={polarity} style={{ height: (period.value[polarity] / total) * 100 + '%' }} />
                ))}
              </div>
            );
          }}
        </ChartColumns>
      </div>
      <p className="chart-note">Proporción entre las publicaciones con tono clasificado en cada período.</p>
      <ChartTable series={series} columns={POLARITY.map(polarity => ({
        label: toneLabels[polarity],
        getValue: period => formatNumber(period.value[polarity]),
      }))} />
    </figure>
  );
}

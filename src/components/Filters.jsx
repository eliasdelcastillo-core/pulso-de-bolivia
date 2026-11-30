import { useState } from 'react';
import { ChevronDown, Search, SlidersHorizontal } from 'lucide-react';
import { DEPARTMENTS } from '../data/departments.js';

function SelectFilter({ label, value, placeholder, options, onChange }) {
  return (
    <label className="field">
      <span>{label}</span>
      <span className="select-control">
        <select value={value} onChange={event => onChange(event.target.value)}>
          <option value="">{placeholder}</option>
          {options.map(option => <option key={option.value} value={option.value}>{option.label}</option>)}
        </select>
        <ChevronDown size={15} aria-hidden="true" />
      </span>
    </label>
  );
}

const periods = [
  { value: '1', label: 'Último día' },
  { value: '3', label: 'Últimos 3 días' },
  { value: '7', label: 'Últimos 7 días' },
  { value: '14', label: 'Últimos 14 días' },
  { value: '30', label: 'Últimos 30 días' },
  { value: 'custom', label: 'Personalizado' },
];

const selectOptions = values => values.map(value => ({ value, label: value }));

function CustomPeriod({ applied, onApply }) {
  const [from, setFrom] = useState(applied.from);
  const [to, setTo] = useState(applied.to);
  const complete = /^\d{4}-\d{2}-\d{2}$/.test(from) && /^\d{4}-\d{2}-\d{2}$/.test(to);
  const reversed = complete && from > to;
  const unchanged = from === applied.from && to === applied.to;

  function submit(event) {
    event.preventDefault();
    if (complete && !reversed && !unchanged) onApply({ from, to });
  }

  return (
    <form className="custom-period" aria-label="Rango de fechas personalizado" onSubmit={submit}>
      <label className="field">
        <span>Fecha inicial</span>
        <input type="date" value={from} required max="9999-12-31" onChange={event => setFrom(event.target.value)} />
      </label>
      <label className="field">
        <span>Fecha final</span>
        <input type="date" value={to} required max="9999-12-31" onChange={event => setTo(event.target.value)}
          aria-invalid={reversed || undefined} aria-describedby={reversed ? 'date-range-error' : undefined} />
      </label>
      <button type="submit" disabled={!complete || reversed || unchanged}>Aplicar fechas</button>
      {reversed && <p className="date-range-error" id="date-range-error" role="alert">
        La fecha final debe ser igual o posterior a la inicial.
      </p>}
    </form>
  );
}

export function Filters({ filters, facets, onChange, onPeriodChange, onClear }) {
  const [custom, setCustom] = useState(Boolean(filters.from && filters.to));
  const hasFilters = Boolean(custom || filters.q || filters.days || filters.source || filters.topic || filters.department);

  function selectPeriod(days) {
    setCustom(days === 'custom');
    if (days !== 'custom') onPeriodChange({ days });
  }

  function clear() {
    setCustom(false);
    onClear();
  }

  return (
    <section className="filters" id="filtros" aria-labelledby="filters-heading">
      <div className="filters-heading">
        <h2 id="filters-heading"><SlidersHorizontal size={18} aria-hidden="true" /> Filtros de cobertura</h2>
        <button className="reset" type="button" onClick={clear} disabled={!hasFilters}>Limpiar filtros</button>
      </div>
      <div className="filter-grid">
        <label className="field search-field">
          <span>Buscar noticias</span>
          <span className="search-control">
            <Search size={17} aria-hidden="true" />
            <input type="search" placeholder="Ej. agua, energía o transporte" value={filters.q}
              onChange={event => onChange('q', event.target.value)} />
          </span>
        </label>
        <SelectFilter label="Período" value={custom ? 'custom' : filters.days} placeholder="Todo el período" options={periods}
          onChange={selectPeriod} />
        <SelectFilter label="Medio" value={filters.source} placeholder="Todos los medios" options={selectOptions(facets.sources)}
          onChange={value => onChange('source', value)} />
        <SelectFilter label="Tema" value={filters.topic} placeholder="Todos los temas" options={selectOptions(facets.topics)}
          onChange={value => onChange('topic', value)} />
        <SelectFilter label="Departamento" value={filters.department} placeholder="Toda Bolivia" options={selectOptions(DEPARTMENTS)}
          onChange={value => onChange('department', value)} />
      </div>
      {custom && <CustomPeriod applied={filters} onApply={onPeriodChange} />}
    </section>
  );
}

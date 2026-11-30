const dateFormatter = new Intl.DateTimeFormat('es-BO', {
  day: 'numeric', month: 'short', timeZone: 'America/La_Paz',
});
const numberFormatter = new Intl.NumberFormat('es-BO');
const percentFormatter = new Intl.NumberFormat('es-BO', { style: 'percent', maximumFractionDigits: 1 });
const changeFormatter = new Intl.NumberFormat('es-BO', { signDisplay: 'always', maximumFractionDigits: 1 });
const monthFormatter = new Intl.DateTimeFormat('es-BO', {
  month: 'short', year: '2-digit', timeZone: 'UTC',
});

export function formatDate(value) {
  const date = value.length === 10 ? value + 'T12:00:00-04:00' : value;
  return dateFormatter.format(new Date(date)).replace(/\.$/, '');
}

export function formatWindow(period) {
  if (period.from === period.to) return formatDate(period.to) + ' ' + period.to.slice(0, 4);
  if (period.from.slice(0, 4) !== period.to.slice(0, 4)) {
    return formatDate(period.from) + ' ' + period.from.slice(0, 4) + '–' +
      formatDate(period.to) + ' ' + period.to.slice(0, 4);
  }
  const sameMonth = period.from.slice(0, 7) === period.to.slice(0, 7);
  const start = sameMonth ? Number(period.from.slice(8)) : formatDate(period.from);
  return start + '–' + formatDate(period.to) + ' ' + period.to.slice(0, 4);
}

export function formatNumber(value) {
  return numberFormatter.format(value);
}

export function formatPercent(value) {
  return percentFormatter.format(value);
}

export function formatPointChange(value) {
  return changeFormatter.format(value) + ' pp';
}

export function formatMonth(date) {
  return monthFormatter.format(new Date(date));
}

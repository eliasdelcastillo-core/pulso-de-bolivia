export const POLARITY = ['positive', 'neutral', 'negative'];

export function emptyPolarity() {
  return { positive: 0, neutral: 0, negative: 0 };
}

export function sumPolarity(counts) {
  return counts.positive + counts.neutral + counts.negative;
}

const dayInMs = 86_400_000;

function dateKey(timestamp) {
  return new Date(timestamp).toISOString().slice(0, 10);
}

export function calendarDays({ from, to }, lastDays) {
  const end = Date.parse(to);
  const start = lastDays
    ? Math.max(Date.parse(from), end - (lastDays - 1) * dayInMs)
    : Date.parse(from);
  const result = [];
  for (let date = start; date <= end; date += dayInMs) result.push(dateKey(date));
  return result;
}

function periodStart(date, unit) {
  if (unit === 'month') return date.slice(0, 7) + '-01';
  if (unit === 'week') {
    const time = Date.parse(date);
    const offset = (new Date(time).getUTCDay() + 6) % 7;
    return dateKey(time - offset * dayInMs);
  }
  return date;
}

export function groupPeriods(daily, unit, getValue) {
  return Object.entries(Object.groupBy(daily, day => periodStart(day.date, unit)))
    .map(([key, days]) => ({
      key,
      from: days[0].date,
      to: days.at(-1).date,
      value: getValue(days),
    }));
}

export function topicCount(day, topic) {
  return day.topics && Object.hasOwn(day.topics, topic) ? day.topics[topic] : 0;
}

export function compareTopics(daily, topics) {
  const length = Math.min(7, Math.floor(daily.length / 2));
  if (!length || !daily.every(day => day.topics)) return null;
  const previous = daily.slice(-2 * length, -length);
  const latest = daily.slice(-length);
  const previousTotal = previous.reduce((sum, day) => sum + day.count, 0);
  const latestTotal = latest.reduce((sum, day) => sum + day.count, 0);
  if (!previousTotal || !latestTotal) return null;

  const changes = topics.map(({ label }) => {
    const before = previous.reduce((sum, day) => sum + topicCount(day, label), 0);
    const now = latest.reduce((sum, day) => sum + topicCount(day, label), 0);
    const delta = (now / latestTotal - before / previousTotal) * 100;
    return { label, before, now, delta };
  });
  return {
    previous: { from: previous[0].date, to: previous.at(-1).date },
    latest: { from: latest[0].date, to: latest.at(-1).date },
    emerging: changes.filter(({ before, now }) => before === 0 && now > 0)
      .sort((a, b) => b.delta - a.delta),
    declining: changes.filter(({ delta }) => delta < -1e-9)
      .sort((a, b) => a.delta - b.delta),
  };
}

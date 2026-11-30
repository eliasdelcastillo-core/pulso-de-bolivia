import { calendarDays, emptyPolarity, sumPolarity } from './analysisPeriods.js';
import { DEPARTMENTS } from './departments.js';

const stopWords = new Set(
  ('ante así bajo cada como con contra cual cuando de del desde donde durante el ella ellos en entre era es esa ese esta estos fue ha hacia ' +
    'hasta hay la las le les lo los más mediante muy nos o otra otros para pero por qué que se según ser sin sobre son su sus tras un una unas unos ya').split(' '),
);

function normalize(value) {
  return value.toLocaleLowerCase('es').normalize('NFD').replace(/\p{Diacritic}/gu, '');
}

function topTerms(items) {
  const counts = new Map();
  for (const { title, summary } of items) {
    const words = (title + ' ' + (summary ?? '')).toLocaleLowerCase('es').match(/\p{L}{3,}/gu) ?? [];
    const terms = new Set(words.filter(word => !stopWords.has(word)));
    for (const term of terms) counts.set(term, (counts.get(term) ?? 0) + 1);
  }
  return [...counts].map(([label, count]) => ({ label, count }))
    .sort((a, b) => b.count - a.count || a.label.localeCompare(b.label, 'es')).slice(0, 6);
}

function sortedLabels(values) {
  return [...new Set(values.filter(Boolean))].sort((a, b) => a.localeCompare(b, 'es'));
}

function byCount(a, b) {
  return b.count - a.count || a.label.localeCompare(b.label, 'es');
}

function countGroups(groups) {
  return Object.entries(groups).map(([label, items]) => ({ label, count: items.length })).sort(byCount);
}

function countTopics(items) {
  return countGroups(Object.groupBy(items, article => article.topic));
}

function countSentiment(items) {
  const counts = emptyPolarity();
  for (const { sentiment } of items) {
    if (sentiment) counts[sentiment]++;
  }
  return counts;
}

function summarizeActors(items, actorCatalog) {
  const byActor = new Map();
  const pairCounts = new Map();
  for (const article of items) {
    const actors = [...new Set(article.actors ?? [])].filter(id => Object.hasOwn(actorCatalog, id)).sort();
    for (const [index, actor] of actors.entries()) {
      if (!byActor.has(actor)) byActor.set(actor, []);
      byActor.get(actor).push(article);
      for (const other of actors.slice(index + 1)) {
        const key = actor + '/' + other;
        if (!pairCounts.has(key)) pairCounts.set(key, { actors: [actor, other], count: 0 });
        pairCounts.get(key).count++;
      }
    }
  }
  return {
    mentions: [...byActor].map(([id, notes]) => ({
      id, ...actorCatalog[id], count: notes.length, topics: countTopics(notes),
    })).sort(byCount),
    cooccurrences: [...pairCounts.values()].sort((a, b) => b.count - a.count),
  };
}

function summarizeRegion(items, levels) {
  if (!levels.length) return [];
  const [level, ...children] = levels;
  const groups = Object.groupBy(items.filter(article => article[level]), article => article[level]);
  return Object.entries(groups).map(([label, notes]) => ({
    label, count: notes.length, children: summarizeRegion(notes, children),
  })).sort(byCount);
}

function summarizePositions(items, actorCatalog) {
  const byTarget = new Map();
  for (const { stance } of items) {
    for (const [id, polarity] of Object.entries(stance ?? {})) {
      if (!byTarget.has(id)) byTarget.set(id, emptyPolarity());
      byTarget.get(id)[polarity]++;
    }
  }
  const targets = Object.entries(actorCatalog).sort(([, a], [, b]) => a.label.localeCompare(b.label, 'es'));
  return targets.map(([id, target]) => {
    const counts = byTarget.get(id) ?? emptyPolarity();
    return { id, ...target, counts, count: sumPolarity(counts) };
  });
}

function summarizeFrames(items) {
  const byFrame = new Map();
  for (const article of items) {
    for (const label of new Set(article.frames ?? [])) {
      if (!byFrame.has(label)) byFrame.set(label, []);
      byFrame.get(label).push(article);
    }
  }
  return {
    assessed: items.filter(article => article.frames?.length).length,
    frames: [...byFrame].map(([label, notes]) => ({
      label, count: notes.length, topics: countTopics(notes),
    })).sort(byCount),
  };
}

function summarize(items, days, actorCatalog) {
  const byDay = Object.groupBy(items, article => article.publishedAt.slice(0, 10));
  const topics = countTopics(items);
  return {
    sourceCount: new Set(items.map(article => article.source)).size,
    topicCount: topics.length,
    daily: days.map(date => {
      const notes = byDay[date] ?? [];
      return {
        date,
        count: notes.length,
        topics: Object.fromEntries(countTopics(notes).map(({ label, count }) => [label, count])),
        sentiment: countSentiment(notes),
      };
    }),
    topics,
    terms: topTerms(items),
    actors: summarizeActors(items, actorCatalog),
    territory: summarizeRegion(items, ['department']),
    sentiment: {
      counts: countSentiment(items),
      emotions: countGroups(Object.groupBy(items.flatMap(({ emotions }) => [...new Set(emotions ?? [])]), emotion => emotion)),
    },
    positions: summarizePositions(items, actorCatalog),
    framing: summarizeFrames(items),
  };
}

export function getCorpusOverview({ articles, sources = [], actors = {} }, filters, limit) {
  const facets = {
    sources: sortedLabels([...sources.map(source => source.name), ...articles.map(article => article.source)]),
    topics: sortedLabels(articles.map(article => article.topic)),
    departments: DEPARTMENTS,
  };
  const dates = articles.map(article => article.publishedAt.slice(0, 10)).sort();
  const availableWindow = dates.length ? { from: dates[0], to: dates.at(-1) } : null;
  const customPeriod = filters.from && filters.to;
  const window = customPeriod && availableWindow ? {
    from: filters.from > availableWindow.from ? filters.from : availableWindow.from,
    to: filters.to < availableWindow.to ? filters.to : availableWindow.to,
  } : availableWindow;
  const days = window ? calendarDays(window, customPeriod ? undefined : Number(filters.days)) : [];
  const selectedDays = new Set(days);
  const keywords = normalize(filters.q).split(/\s+/).filter(Boolean);
  const matches = articles.filter(article => {
    const searchable = normalize([article.title, article.summary, article.source, article.topic, article.department].join(' '));
    return selectedDays.has(article.publishedAt.slice(0, 10)) &&
      (!filters.source || article.source === filters.source) &&
      (!filters.topic || article.topic === filters.topic) &&
      (!filters.department || article.department === filters.department) &&
      keywords.every(word => searchable.includes(word));
  });

  const start = (filters.page - 1) * limit;

  return {
    window: availableWindow,
    facets,
    total: matches.length,
    articles: matches.slice(start, start + limit),
    analytics: summarize(matches, days, actors),
  };
}

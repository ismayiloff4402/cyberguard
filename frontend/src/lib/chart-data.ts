// Pure helpers that shape API data for charts (unit tested).

export const SERIES_COLORS = ["var(--chart-1)", "var(--chart-2)", "var(--chart-3)", "var(--chart-4)", "var(--chart-5)"];
export const MAX_SERIES = SERIES_COLORS.length;

export interface HistoryPoint {
  domain_id: string;
  hostname: string;
  score: number;
  date: string;
}

export interface Series {
  id: string;
  name: string;
  color: string;
}

/** Split domains into fixed groups of at most five so a colour always belongs to the same domain within a view. */
export function groupSeries(domains: { id: string; hostname: string }[]): Series[][] {
  const groups: Series[][] = [];
  domains.forEach((d, i) => {
    const g = Math.floor(i / MAX_SERIES);
    groups[g] ??= [];
    groups[g].push({ id: d.id, name: d.hostname, color: SERIES_COLORS[i % MAX_SERIES] });
  });
  return groups;
}

export type ChartRow = { t: number } & Record<string, number>;

/** One row per scan time; each series column holds that domain's score at that time. */
export function pivotHistory(points: HistoryPoint[], series: Series[]): ChartRow[] {
  const ids = new Set(series.map((s) => s.id));
  const rows: ChartRow[] = [];
  for (const p of points) {
    if (!ids.has(p.domain_id)) continue;
    const t = new Date(p.date).getTime();
    if (Number.isNaN(t)) continue;
    rows.push({ t, [p.domain_id]: p.score } as ChartRow);
  }
  rows.sort((a, b) => a.t - b.t);
  return rows;
}

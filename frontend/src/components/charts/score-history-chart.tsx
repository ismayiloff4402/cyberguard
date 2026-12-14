"use client";

import { useMemo, useState } from "react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Table2, ChartLine } from "lucide-react";
import { groupSeries, pivotHistory, type HistoryPoint } from "@/lib/chart-data";
import { formatDateTime, formatShortDate } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

const GRADE_TICKS = [0, 50, 65, 80, 90, 100];

interface TooltipPayload {
  dataKey: string;
  value: number;
  color: string;
  name: string;
}

function ChartTooltip({ active, payload, label }: { active?: boolean; payload?: TooltipPayload[]; label?: number }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-md border border-border-strong bg-popover px-3 py-2 text-xs shadow-xl">
      <p className="mb-1 text-muted-foreground">{formatDateTime(new Date(label ?? 0))}</p>
      {payload.map((p) => (
        <p key={p.dataKey} className="flex items-center gap-2">
          <span className="inline-block size-2 rounded-full" style={{ background: p.color }} aria-hidden />
          <span className="text-foreground">{p.name}</span>
          <span className="tabular ml-auto pl-3 font-semibold text-foreground">{p.value}</span>
        </p>
      ))}
    </div>
  );
}

export function ScoreHistoryChart({
  points,
  domains,
  height = 260,
}: {
  points: HistoryPoint[];
  domains: { id: string; hostname: string }[];
  height?: number;
}) {
  const groups = useMemo(() => groupSeries(domains), [domains]);
  const [groupIndex, setGroupIndex] = useState(0);
  const [asTable, setAsTable] = useState(false);
  const series = useMemo(() => groups[Math.min(groupIndex, Math.max(groups.length - 1, 0))] ?? [], [groups, groupIndex]);
  const rows = useMemo(() => pivotHistory(points, series), [points, series]);
  const visible = series.filter((s) => rows.some((r) => r[s.id] !== undefined));

  if (!rows.length) {
    return (
      <div className="flex items-center justify-center rounded-md border border-dashed border-border-strong text-sm text-muted-foreground" style={{ height }}>
        Scores appear here after the first completed assessment.
      </div>
    );
  }

  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center gap-x-4 gap-y-2">
        {groups.length > 1 && (
          <Select value={String(groupIndex)} onValueChange={(v) => setGroupIndex(Number(v))}>
            <SelectTrigger className="h-8 w-48" aria-label="Domains shown">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {groups.map((g, i) => (
                <SelectItem key={i} value={String(i)}>
                  Domains {i * 5 + 1} to {i * 5 + g.length}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        )}
        {visible.length > 1 && (
          <ul className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground" aria-label="Legend">
            {visible.map((s) => (
              <li key={s.id} className="flex items-center gap-1.5">
                <span className="inline-block h-0.5 w-4 rounded-full" style={{ background: s.color }} aria-hidden />
                {s.name}
              </li>
            ))}
          </ul>
        )}
        <Button variant="ghost" size="sm" className="ml-auto text-muted-foreground" onClick={() => setAsTable((v) => !v)}>
          {asTable ? <ChartLine /> : <Table2 />}
          {asTable ? "Show chart" : "Show table"}
        </Button>
      </div>
      {asTable ? (
        <div className="max-h-72 overflow-auto rounded-md border">
          <table className="w-full text-sm">
            <thead className="sticky top-0 bg-card">
              <tr className="border-b text-left text-xs text-muted-foreground">
                <th className="px-3 py-2 font-medium">Date</th>
                {visible.map((s) => (
                  <th key={s.id} className="px-3 py-2 text-right font-medium">{s.name}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {[...rows].reverse().map((r, i) => (
                <tr key={i} className="border-b border-border/60 last:border-0">
                  <td className="px-3 py-1.5 text-muted-foreground">{formatDateTime(new Date(r.t))}</td>
                  {visible.map((s) => (
                    <td key={s.id} className="tabular px-3 py-1.5 text-right">{r[s.id] ?? ""}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div style={{ height }} className="-ml-2">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={rows} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
              <CartesianGrid stroke="#1b2740" vertical={false} />
              <XAxis
                dataKey="t"
                type="number"
                scale="time"
                domain={["dataMin", "dataMax"]}
                tickFormatter={(t: number) => formatShortDate(new Date(t))}
                stroke="#3a4a68"
                tick={{ fill: "#93a0b8", fontSize: 11 }}
                tickLine={false}
                axisLine={{ stroke: "#22304a" }}
                minTickGap={28}
                padding={{ left: 12, right: 12 }}
              />
              <YAxis
                domain={[0, 100]}
                ticks={GRADE_TICKS}
                width={34}
                tick={{ fill: "#93a0b8", fontSize: 11 }}
                tickLine={false}
                axisLine={false}
              />
              <Tooltip content={<ChartTooltip />} cursor={{ stroke: "#4f5f7d", strokeWidth: 1 }} />
              {visible.map((s) => (
                <Line
                  key={s.id}
                  dataKey={s.id}
                  name={s.name}
                  type="monotone"
                  stroke={s.color}
                  strokeWidth={2}
                  connectNulls
                  dot={{ r: 4, strokeWidth: 2, stroke: "#0f1729", fill: s.color }}
                  activeDot={{ r: 5, strokeWidth: 2, stroke: "#0f1729" }}
                  isAnimationActive={false}
                />
              ))}
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  );
}

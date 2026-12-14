"use client";

import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { formatDate, formatShortDate } from "@/lib/format";

function BarTooltip({ active, payload, label, unit }: { active?: boolean; payload?: { value: number }[]; label?: string; unit: string }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-md border border-border-strong bg-popover px-3 py-2 text-xs shadow-xl">
      <p className="text-muted-foreground">{formatDate(label)}</p>
      <p className="tabular mt-0.5 font-semibold">
        {payload[0].value} {unit}
      </p>
    </div>
  );
}

/** One measure per chart (no dual axes). Missing days are filled with zero so gaps read as zero, not as absent data. */
export function DailyBars({ data, days, unit, height = 180 }: { data: { date: string; count: number }[]; days: number; unit: string; height?: number }) {
  const byDate = new Map(data.map((d) => [d.date.slice(0, 10), d.count]));
  const rows: { date: string; count: number }[] = [];
  const today = new Date();
  for (let i = days - 1; i >= 0; i--) {
    const d = new Date(Date.UTC(today.getUTCFullYear(), today.getUTCMonth(), today.getUTCDate() - i));
    const key = d.toISOString().slice(0, 10);
    rows.push({ date: key, count: byDate.get(key) ?? 0 });
  }
  return (
    <div style={{ height }} className="-ml-2">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={rows} margin={{ top: 8, right: 8, bottom: 0, left: 0 }} barCategoryGap={2}>
          <CartesianGrid stroke="#1b2740" vertical={false} />
          <XAxis
            dataKey="date"
            tickFormatter={(d: string) => formatShortDate(d)}
            tick={{ fill: "#93a0b8", fontSize: 11 }}
            tickLine={false}
            axisLine={{ stroke: "#22304a" }}
            minTickGap={24}
          />
          <YAxis allowDecimals={false} width={30} tick={{ fill: "#93a0b8", fontSize: 11 }} tickLine={false} axisLine={false} />
          <Tooltip content={<BarTooltip unit={unit} />} cursor={{ fill: "#1a2740" }} />
          <Bar dataKey="count" fill="var(--chart-1)" radius={[4, 4, 0, 0]} maxBarSize={18} isAnimationActive={false} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

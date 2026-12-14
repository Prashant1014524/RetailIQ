import type { ReactNode } from "react";
import type { UseQueryResult } from "@tanstack/react-query";
import {
  Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, ResponsiveContainer,
  Scatter, ScatterChart, Tooltip, XAxis, YAxis,
} from "recharts";
import { ArrowDown, ArrowUp, CircleAlert, Database, LoaderCircle } from "lucide-react";
import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";
import { datasetLabel, type Row } from "./api";

export const palette = ["#386c58", "#80a994", "#d6a358", "#7d80b7", "#bf8d9c", "#a0a950", "#458ca0", "#9e735d"];
export const money = (value: number, currency = "USD", digits = 0) =>
  new Intl.NumberFormat("en-US", { style: "currency", currency, maximumFractionDigits: digits }).format(value);
export const num = (value: number) => new Intl.NumberFormat("en-US").format(value);
export const percent = (value: number) => new Intl.NumberFormat("en-US", { style: "percent", maximumFractionDigits: 1 }).format(value);
export const human = (label: string) => label.replaceAll("_", " ").replaceAll("-", " ");
export const cn = (...parts: ClassValue[]) => twMerge(clsx(parts));

export function Button({ className, ...props }: React.ButtonHTMLAttributes<HTMLButtonElement>) {
  return <button {...props} className={cn("button", className)} />;
}

export function Title({ title, subtitle, dataset, children }: {
  title: string; subtitle: string; dataset?: string; children?: ReactNode;
}) {
  return <header className="page-title">
    <div><h1>{title}</h1><p>{subtitle}</p></div>
    <div className="title-actions">
      {dataset && <span className="data-label"><Database size={15} /> {datasetLabel[dataset]}</span>}
      {children}
    </div>
  </header>;
}

export function Panel({ title, subtitle, action, children, className }: {
  title: string; subtitle?: string; action?: ReactNode; children: ReactNode; className?: string;
}) {
  return <section className={cn("panel", className)}>
    <header className="panel-head"><div><h2>{title}</h2>{subtitle && <p>{subtitle}</p>}</div>{action}</header>
    {children}
  </section>;
}

export function Status({ message, loading = false }: { message: string; loading?: boolean }) {
  return <div className="status" role={loading ? "status" : "alert"}>
    {loading ? <LoaderCircle size={18} className="spin" /> : <CircleAlert size={18} />}{message}
  </div>;
}

export function Query<T>({ result, children }: { result: UseQueryResult<T>; children: (data: T) => ReactNode }) {
  if (result.isPending) return <Status loading message="Loading data…" />;
  if (result.isError) return <Status message={result.error.message} />;
  return children(result.data);
}

export function Metric({ label, value, note, icon }: {
  label: string; value: ReactNode; note?: string; icon?: ReactNode;
}) {
  return <div className="metric"><div className="metric-label">{icon && <span className="metric-icon">{icon}</span>}{label}</div>
    <strong>{value}</strong>{note && <small>{note}</small>}</div>;
}

export function Bars({ data, value = "revenue", format = (amount) => num(amount), color = palette[0] }: {
  data: { name: string }[]; value?: string; format?: (amount: number) => string; color?: string;
}) {
  return <div className="chart" role="img" aria-label={`Bar chart of ${human(value)} by ${data.map(row => row.name).join(", ")}`}>
    <ResponsiveContainer width="100%" height="100%" minWidth={0}>
      <BarChart data={data} margin={{ top: 12, right: 12, left: 0, bottom: 0 }}>
        <CartesianGrid vertical={false} stroke="var(--line)" strokeDasharray="4 4" />
        <XAxis dataKey="name" tickLine={false} axisLine={false} tick={{ fontSize: 11, fill: "var(--muted)" }} />
        <YAxis width={63} tickLine={false} axisLine={false} tick={{ fontSize: 11, fill: "var(--muted)" }} tickFormatter={format} />
        <Tooltip formatter={(amount) => format(Number(amount))} cursor={{ fill: "var(--soft)" }} />
        <Bar dataKey={value} name={human(value)} radius={[6, 6, 0, 0]} fill={color} maxBarSize={74} isAnimationActive={false}>
          {data.map((row, index) => <Cell key={row.name} fill={index === 0 ? color : palette[1]} />)}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  </div>;
}

export function Lines({ data, keys, x }: { data: Row[]; keys: string[]; x: string }) {
  return <div className="chart" role="img" aria-label={`Line chart of ${keys.map(human).join(", ")}`}>
    <ResponsiveContainer width="100%" height="100%" minWidth={0}>
      <LineChart data={data} margin={{ top: 12, right: 20, bottom: 4, left: 0 }}>
        <CartesianGrid stroke="var(--line)" strokeDasharray="4 4" />
        <XAxis dataKey={x} tickLine={false} axisLine={false} tick={{ fontSize: 11, fill: "var(--muted)" }} />
        <YAxis tickLine={false} axisLine={false} tick={{ fontSize: 11, fill: "var(--muted)" }} />
        <Tooltip /><Legend />
        {keys.map((key, index) => <Line key={key} type="linear" dataKey={key} name={human(key)} stroke={palette[index % 8]} dot={false} strokeWidth={2} isAnimationActive={false} />)}
      </LineChart>
    </ResponsiveContainer>
  </div>;
}

export function Points({ data, groups = "segment", xName = "Component 1", yName = "Component 2" }: {
  data: { x: number; y: number; segment?: number }[]; groups?: string; xName?: string; yName?: string;
}) {
  const ids = [...new Set(data.map(row => row.segment ?? 0))].sort();
  return <div className="chart" role="img" aria-label={`Scatter chart. ${xName} by ${yName}.`}>
    <ResponsiveContainer width="100%" height="100%" minWidth={0}>
      <ScatterChart margin={{ top: 12, right: 14, bottom: 4, left: 0 }}>
        <CartesianGrid stroke="var(--line)" strokeDasharray="4 4" />
        <XAxis type="number" dataKey="x" name={xName} tickLine={false} tick={{ fontSize: 11, fill: "var(--muted)" }} />
        <YAxis type="number" dataKey="y" name={yName} tickLine={false} tick={{ fontSize: 11, fill: "var(--muted)" }} />
        <Tooltip />{ids.length > 1 && <Legend />}
        {ids.map((id, index) => <Scatter key={id} name={ids.length > 1 ? `${groups} ${id + 1}` : yName}
          data={data.filter(row => (row.segment ?? 0) === id)} fill={palette[index % 8]} fillOpacity={0.55} isAnimationActive={false} />)}
      </ScatterChart>
    </ResponsiveContainer>
  </div>;
}

export type Column = { key: string; label: string; render?: (value: string | number | boolean | null, row: Row) => ReactNode };

export function Table({ rows, columns }: { rows: Row[]; columns: Column[] }) {
  if (rows.length === 0) return <p className="empty">No records match the current selection.</p>;
  return <div className="table-scroll"><table><thead><tr>
    {columns.map(col => <th key={col.key} scope="col">{col.label}</th>)}
  </tr></thead><tbody>
    {rows.map((row, index) => <tr key={`${row.customer_id ?? row.id ?? row.name ?? ""}-${index}`}>
      {columns.map(col => <td key={col.key}>{col.render ? col.render(row[col.key], row) : String(row[col.key] ?? "—")}</td>)}
    </tr>)}
  </tbody></table></div>;
}

export function Pager({ offset, total, limit, update }: { offset: number; total: number; limit: number; update: (offset: number) => void }) {
  return <div className="pager">
    <span>{total ? `${num(offset + 1)}–${num(Math.min(offset + limit, total))} of ${num(total)}` : "0 records"}</span>
    <Button className="secondary" disabled={offset <= 0} onClick={() => update(Math.max(0, offset - limit))}><ArrowUp size={14} /> Previous</Button>
    <Button className="secondary" disabled={offset + limit >= total} onClick={() => update(offset + limit)}>Next <ArrowDown size={14} /></Button>
  </div>;
}

export function ModelSelect({ rows, scope }: { rows: { id: string; category: string; algorithm: string }[]; scope: string }) {
  return <label>Model<select name="model_id" defaultValue="">
    <option value="">Selected model</option>
    {rows.filter(row => row.category === scope).map(row => <option key={row.id} value={row.id}>{human(row.algorithm)}</option>)}
  </select></label>;
}

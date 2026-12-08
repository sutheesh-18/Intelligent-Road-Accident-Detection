import { Loader2 } from "lucide-react";
import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode, SelectHTMLAttributes } from "react";
import type { AccidentStatus, Severity } from "../services/types";

export const cx = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(" ");
export const fmtDate = (iso?: string | null) => (iso ? new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }) : "-");
export const fmtDur = (s: number) => { const m = Math.floor(s / 60); return `${m}:${String(Math.floor(s % 60)).padStart(2, "0")}`; };
export const fmtBytes = (b: number) => (b > 1e9 ? `${(b / 1e9).toFixed(2)} GB` : b > 1e6 ? `${(b / 1e6).toFixed(1)} MB` : `${Math.max(1, Math.round(b / 1e3))} KB`);

export function Card({ title, action, children, className = "", pad = true }: { title?: ReactNode; action?: ReactNode; children: ReactNode; className?: string; pad?: boolean }) {
  return (
    <section className={cx("rounded-panel border border-line bg-panel", className)}>
      {(title || action) && (
        <header className="flex items-center justify-between gap-3 border-b border-line px-4 py-3">
          <h2 className="text-sm font-semibold tracking-wide">{title}</h2>{action}
        </header>
      )}
      <div className={pad ? "p-4" : ""}>{children}</div>
    </section>
  );
}

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div><h1 className="text-xl font-bold">{title}</h1>{subtitle && <p className="mt-1 max-w-3xl text-sm text-muted">{subtitle}</p>}</div>
      {actions}
    </div>
  );
}

export function Stat({ label, value, hint, tone }: { label: string; value: ReactNode; hint?: ReactNode; tone?: "minor" | "moderate" | "severe" | "ok" }) {
  const bar = { minor: "bg-minor", moderate: "bg-moderate", severe: "bg-severe", ok: "bg-ok" }[tone ?? "ok"];
  return (
    <div className="relative overflow-hidden rounded-panel border border-line bg-panel p-4">
      <span className={cx("absolute inset-y-0 left-0 w-1", tone ? bar : "bg-line")} />
      <div className="text-xs font-medium uppercase tracking-wider text-muted">{label}</div>
      <div className="mt-1 text-3xl font-bold leading-none">{value}</div>
      {hint && <div className="mt-2 text-xs text-muted">{hint}</div>}
    </div>
  );
}

const sevCls: Record<Severity, string> = { minor: "bg-minor/15 text-minor", moderate: "bg-moderate/15 text-moderate", severe: "bg-severe/15 text-severe" };
export function SeverityBadge({ severity }: { severity?: Severity | null }) {
  if (!severity) return <span className="text-muted">-</span>;
  return <span className={cx("inline-flex items-center rounded px-2 py-0.5 text-xs font-semibold uppercase", sevCls[severity])}>{severity}</span>;
}
const stCls: Record<string, string> = {
  pending: "bg-moderate/15 text-moderate", verified: "bg-ok/15 text-ok", rejected: "bg-raised text-muted",
  completed: "bg-ok/15 text-ok", processed: "bg-ok/15 text-ok", running: "bg-minor/15 text-minor", processing: "bg-minor/15 text-minor",
  queued: "bg-raised text-muted", uploaded: "bg-raised text-muted", failed: "bg-severe/15 text-severe", cancelled: "bg-raised text-muted",
};
export function StatusBadge({ status }: { status: AccidentStatus | string }) {
  return <span className={cx("inline-flex items-center gap-1.5 rounded px-2 py-0.5 text-xs font-semibold capitalize", stCls[status] ?? "bg-raised text-muted")}>
    {(status === "running" || status === "processing") && <Loader2 size={11} className="animate-spin" />}{status}</span>;
}

export function Spinner({ label = "Loading..." }: { label?: string }) {
  return <div role="status" className="flex items-center justify-center gap-2 py-10 text-sm text-muted"><Loader2 className="animate-spin" size={18} />{label}</div>;
}
export function ErrorBox({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="flex items-center justify-between gap-3 rounded-panel border border-severe/40 bg-severe/10 px-4 py-3 text-sm text-severe">
      <span>{message}</span>{onRetry && <button onClick={onRetry} className="font-semibold underline">Retry</button>}
    </div>
  );
}
export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return <div className="px-4 py-10 text-center"><p className="font-semibold">{title}</p>{children && <p className="mx-auto mt-1 max-w-md text-sm text-muted">{children}</p>}</div>;
}
export function Notice({ tone = "info", children }: { tone?: "info" | "warn"; children: ReactNode }) {
  return <div className={cx("rounded-panel border px-4 py-3 text-sm", tone === "warn" ? "border-moderate/40 bg-moderate/10" : "border-line bg-raised")}>{children}</div>;
}

export function Button({ variant = "primary", loading, className = "", children, ...p }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "ghost" | "danger"; loading?: boolean }) {
  const v = { primary: "bg-brand text-brand-ink hover:opacity-90", ghost: "border border-line bg-panel hover:bg-raised", danger: "bg-severe text-white hover:opacity-90" }[variant];
  return (
    <button {...p} disabled={p.disabled || loading} className={cx("inline-flex items-center justify-center gap-2 rounded-panel px-3.5 py-2 text-sm font-semibold transition disabled:cursor-not-allowed disabled:opacity-50", v, className)}>
      {loading && <Loader2 size={14} className="animate-spin" />}{children}
    </button>
  );
}
const field = "w-full rounded-panel border border-line bg-bg px-3 py-2 text-sm placeholder:text-muted";
export const Input = (p: InputHTMLAttributes<HTMLInputElement>) => <input {...p} className={cx(field, p.className)} />;
export const Select = (p: SelectHTMLAttributes<HTMLSelectElement>) => <select {...p} className={cx(field, p.className)} />;
export function Label({ text, children }: { text: string; children: ReactNode }) {
  return <label className="block text-xs font-medium text-muted"><span className="mb-1 block">{text}</span>{children}</label>;
}
export function ProgressBar({ value, tone = "brand" }: { value: number; tone?: string }) {
  return <div className="h-2 w-full overflow-hidden rounded bg-raised" role="progressbar" aria-valuenow={Math.round(value * 100)} aria-valuemin={0} aria-valuemax={100}>
    <div className={cx("h-full transition-all", tone === "brand" ? "bg-brand" : tone)} style={{ width: `${Math.min(100, Math.max(0, value * 100))}%` }} /></div>;
}
export function Pager({ page, pageSize, total, onChange }: { page: number; pageSize: number; total: number; onChange: (p: number) => void }) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  return (
    <div className="flex items-center justify-between border-t border-line px-4 py-2.5 text-sm text-muted">
      <span>{total} record{total === 1 ? "" : "s"}</span>
      <div className="flex items-center gap-2">
        <Button variant="ghost" className="!py-1" disabled={page <= 1} onClick={() => onChange(page - 1)}>Prev</Button>
        <span>Page {page} / {pages}</span>
        <Button variant="ghost" className="!py-1" disabled={page >= pages} onClick={() => onChange(page + 1)}>Next</Button>
      </div>
    </div>
  );
}
export const Th = ({ children, className = "" }: { children?: ReactNode; className?: string }) => <th className={cx("px-4 py-2 text-left text-xs font-semibold uppercase tracking-wider text-muted", className)}>{children}</th>;
export const Td = ({ children, className = "" }: { children?: ReactNode; className?: string }) => <td className={cx("px-4 py-2.5 align-middle", className)}>{children}</td>;
export const SEV_COLOR = { minor: "rgb(var(--minor))", moderate: "rgb(var(--moderate))", severe: "rgb(var(--severe))" } as const;
export const confText = (c: number | null | undefined) => (c == null ? "n/a" : `${(c * 100).toFixed(0)}%`);

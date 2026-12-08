import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Card, Empty, ErrorBox, Notice, PageHeader, SEV_COLOR, SeverityBadge, Spinner, Td, Th, confText, fmtDate } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { api } from "../services/api";

export function ConfusionMatrix({ labels, matrix }: { labels: string[]; matrix: number[][] }) {
  const max = Math.max(1, ...matrix.flat());
  return (
    <div className="overflow-x-auto"><table className="text-sm"><thead><tr><th className="p-2 text-xs text-muted">actual \ predicted</th>{labels.map((l) => <th key={l} className="p-2 text-xs capitalize text-muted">{l}</th>)}</tr></thead><tbody>
      {matrix.map((row, i) => <tr key={i}><th className="p-2 text-right text-xs capitalize text-muted">{labels[i]}</th>{row.map((v, j) => (
        <td key={j} className="h-12 w-20 border border-line text-center font-semibold" style={{ background: `rgb(var(--brand) / ${0.08 + 0.6 * (v / max)})` }}>{v}</td>))}</tr>)}</tbody></table></div>
  );
}

export default function SeverityAnalysis() {
  const acc = useAsync(() => api.accidents({ page_size: 200, sort_by: "detected_at" }), []);
  const ev = useAsync(() => api.evaluation(), []);
  if (acc.loading) return <Spinner />;
  if (acc.error) return <ErrorBox message={acc.error} onRetry={() => acc.reload()} />;
  const items = acc.data?.items ?? [];
  const counts = (["minor", "moderate", "severe"] as const).map((k) => ({ name: k, count: items.filter((a) => a.severity?.severity === k).length }));
  const heur = items.filter((a) => a.severity?.method === "heuristic").length;
  const sev = ev.data?.severity;
  return (
    <>
      <PageHeader title="Severity Analysis" subtitle="Visual severity classes (Minor / Moderate / Severe) predicted from vehicle motion around the collision." />
      <Notice tone="warn"><b>Visual severity only.</b> Real injury severity cannot be determined from ordinary traffic video. Treat these classes as a triage hint for the reviewer, never as a medical or insurance assessment.</Notice>
      <div className="mt-4 grid gap-4 xl:grid-cols-3">
        <Card title="Predictions by class">{!items.length ? <Empty title="No accidents yet" /> : <div className="h-56"><ResponsiveContainer><BarChart data={counts} margin={{ left: -20 }}><CartesianGrid stroke="rgb(var(--line))" strokeDasharray="3 3" />
          <XAxis dataKey="name" tick={{ fontSize: 12, fill: "rgb(var(--muted))" }} /><YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "rgb(var(--muted))" }} />
          <Tooltip contentStyle={{ background: "rgb(var(--panel))", border: "1px solid rgb(var(--line))", fontSize: 12 }} /><Bar isAnimationActive={false} dataKey="count" radius={3}>{counts.map((c) => <Cell key={c.name} fill={SEV_COLOR[c.name as keyof typeof SEV_COLOR]} />)}</Bar></BarChart></ResponsiveContainer></div>}</Card>
        <Card title="Method in use" className="xl:col-span-2">
          <p className="text-sm">{sev ? <>A trained XGBoost model is evaluated on held-out data (below).</> : <>No trained severity model/evaluation exists yet. Predictions use a <b>transparent heuristic score</b> (relative speed, speed loss, direction change, motorcycle/heavy vehicle involvement, time stopped, shape change). It is <b>uncalibrated</b> and reports <b>no confidence value</b>, because any such number would be invented.</>}</p>
          {items.length > 0 && <p className="mt-2 text-sm text-muted">{heur} of {items.length} shown predictions use the heuristic.</p>}
        </Card>
      </div>
      <Card title="Held-out model evaluation (XGBoost)" className="mt-4">
        {!sev ? <Empty title="Not evaluated">Train with <code>training/train_severity.py</code> on labelled events; the confusion matrix and classification report appear here.</Empty> : (
          <div className="grid gap-6 lg:grid-cols-2">
            <div><p className="mb-2 text-sm text-muted">Test split ({sev.n_test} events) - accuracy {(sev.accuracy * 100).toFixed(1)}%, macro-F1 {sev.macro_f1.toFixed(3)}</p><ConfusionMatrix {...sev.confusion_matrix} /></div>
            <table className="text-sm"><thead><tr><Th>Class</Th><Th>Precision</Th><Th>Recall</Th><Th>F1</Th><Th>Support</Th></tr></thead><tbody>
              {sev.confusion_matrix.labels.map((l: string) => { const r = sev.classification_report[l]; return <tr key={l} className="border-t border-line"><Td className="capitalize">{l}</Td><Td>{r.precision.toFixed(2)}</Td><Td>{r.recall.toFixed(2)}</Td><Td>{r["f1-score"].toFixed(2)}</Td><Td>{r.support}</Td></tr>; })}</tbody></table>
          </div>)}
      </Card>
      <Card title="Per-accident severity details" className="mt-4" pad={false}>
        {!items.length ? <Empty title="No accidents yet" /> : <div className="max-h-[28rem] overflow-auto"><table className="w-full text-sm"><thead className="sticky top-0 bg-panel"><tr className="border-b border-line"><Th>Accident</Th><Th>Detected</Th><Th>Severity</Th><Th>Method</Th><Th>Score</Th><Th>Confidence</Th><Th>Rel. speed</Th><Th>Speed loss</Th></tr></thead><tbody>
          {items.map((a) => <tr key={a.id} className="border-b border-line last:border-0"><Td><Link className="font-semibold text-brand" to={`/accidents/${a.id}`}>{a.accident_uid}</Link></Td><Td>{fmtDate(a.detected_at)}</Td>
            <Td><SeverityBadge severity={a.severity?.severity} /></Td><Td>{a.severity?.method}</Td><Td>{a.severity?.score.toFixed(2)}</Td><Td>{confText(a.severity?.confidence)}</Td>
            <Td>{a.severity?.features.rel_speed_at_impact?.toFixed(3)}</Td><Td>{a.severity ? `${(a.severity.features.max_drop_ratio * 100).toFixed(0)}%` : "-"}</Td></tr>)}</tbody></table></div>}
      </Card>
    </>
  );
}

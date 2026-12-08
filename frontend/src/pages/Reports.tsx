import { FileDown } from "lucide-react";
import { useState } from "react";
import { Button, Card, Empty, ErrorBox, Input, Label, Notice, PageHeader, Select, Spinner, Stat } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { api, downloadFile } from "../services/api";
import { ConfusionMatrix } from "./SeverityAnalysis";

export default function Reports() {
  const stats = useAsync(() => api.stats(), []);
  const ev = useAsync(() => api.evaluation(), []);
  const [from, setFrom] = useState(""); const [to, setTo] = useState(""); const [sev, setSev] = useState(""); const [st, setSt] = useState("");
  const [busy, setBusy] = useState<string | null>(null); const [err, setErr] = useState<string | null>(null);
  async function dl(key: string, path: string, name: string) {
    setBusy(key); setErr(null);
    try { await downloadFile(path, name); } catch (e) { setErr(e instanceof Error ? e.message : String(e)); } finally { setBusy(null); }
  }
  const q = new URLSearchParams(Object.entries({ date_from: from, date_to: to, severity: sev, status: st }).filter(([, v]) => v)).toString();
  const d = stats.data; const m = ev.data;
  return (
    <>
      <PageHeader title="Reports" subtitle="Download accident summaries and statistics, and review measured model performance." />
      {err && <div className="mb-3"><ErrorBox message={err} /></div>}
      <div className="grid gap-4 lg:grid-cols-3">
        <Card title="Accident summary (CSV)" className="lg:col-span-2">
          <div className="grid gap-3 sm:grid-cols-4">
            <Label text="From"><Input type="date" value={from} onChange={(e) => setFrom(e.target.value)} /></Label><Label text="To"><Input type="date" value={to} onChange={(e) => setTo(e.target.value)} /></Label>
            <Label text="Severity"><Select value={sev} onChange={(e) => setSev(e.target.value)}><option value="">All</option><option value="minor">Minor</option><option value="moderate">Moderate</option><option value="severe">Severe</option></Select></Label>
            <Label text="Status"><Select value={st} onChange={(e) => setSt(e.target.value)}><option value="">All</option><option value="pending">Pending</option><option value="verified">Verified</option><option value="rejected">Rejected</option></Select></Label></div>
          <Button className="mt-4" loading={busy === "csv"} onClick={() => dl("csv", `/api/reports/accidents.csv${q ? `?${q}` : ""}`, "accident_summary.csv")}><FileDown size={15} />Download CSV</Button>
        </Card>
        <Card title="PDF reports"><div className="space-y-2">
          <Button variant="ghost" className="w-full" loading={busy === "sum"} onClick={() => dl("sum", "/api/reports/summary.pdf", "statistics_summary.pdf")}><FileDown size={15} />Accident statistics (PDF)</Button>
          <Button variant="ghost" className="w-full" loading={busy === "eval"} onClick={() => dl("eval", "/api/reports/model-evaluation.pdf", "model_evaluation.pdf")}><FileDown size={15} />Model evaluation (PDF)</Button>
          <p className="text-xs text-muted">Per-accident PDFs: open an accident and press "PDF report".</p></div></Card>
      </div>
      <h2 className="mb-3 mt-6 text-sm font-semibold uppercase tracking-wider text-muted">Accident statistics</h2>
      {stats.loading ? <Spinner /> : d && <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-7">
        <Stat label="Detected" value={d.total_accidents} /><Stat label="Minor" value={d.severity.minor} tone="minor" /><Stat label="Moderate" value={d.severity.moderate} tone="moderate" /><Stat label="Severe" value={d.severity.severe} tone="severe" />
        <Stat label="Pending" value={d.pending_verification} /><Stat label="Verified" value={d.verified} tone="ok" /><Stat label="Rejected" value={d.rejected} hint="false alarms" /></div>}
      <h2 className="mb-3 mt-6 text-sm font-semibold uppercase tracking-wider text-muted">Model evaluation (measured, held-out data)</h2>
      {ev.loading ? <Spinner /> : (
        <div className="grid gap-4 lg:grid-cols-3">
          <Card title="Vehicle detection (YOLO)">{!m?.vehicle ? <Empty title="No evaluation">Pretrained weights are used as-is. Run <code>evaluate.py vehicle --save</code> on your annotated test set to get mAP / precision / recall.</Empty> :
            <dl className="space-y-1 text-sm">{(["mAP50", "mAP50-95", "precision", "recall"] as const).map((k) => <div key={k} className="flex justify-between"><dt className="text-muted">{k}</dt><dd className="font-semibold">{Number(m.vehicle[k]).toFixed(3)}</dd></div>)}<p className="pt-2 text-xs text-muted">{m.vehicle.weights} - {m.vehicle.split} split</p></dl>}</Card>
          <Card title="Accident detection (CNN-LSTM)">{!m?.accident ? <Empty title="No trained model">Using rule-based detection; accuracy has not been measured. Train with <code>train_accident.py</code> on labelled video.</Empty> : <div className="space-y-2 text-sm">
            {(["precision", "recall", "f1"] as const).map((k) => <div key={k} className="flex justify-between"><span className="text-muted">{k} (model)</span><b>{m.accident.test[k].toFixed(3)}</b></div>)}
            <div className="flex justify-between"><span className="text-muted">F1 rule-only baseline</span><b>{m.accident.rule_baseline_test.f1.toFixed(3)}</b></div>
            <ConfusionMatrix {...m.accident.test.confusion_matrix} /></div>}</Card>
          <Card title="Severity (XGBoost)">{!m?.severity ? <Empty title="No trained model">Heuristic in use. Train with <code>train_severity.py</code>.</Empty> : <div className="space-y-2 text-sm">
            <div className="flex justify-between"><span className="text-muted">Accuracy</span><b>{(m.severity.accuracy * 100).toFixed(1)}%</b></div><div className="flex justify-between"><span className="text-muted">Macro F1</span><b>{m.severity.macro_f1.toFixed(3)}</b></div>
            <ConfusionMatrix {...m.severity.confusion_matrix} /></div>}</Card>
        </div>)}
      <div className="mt-4"><Notice>Figures appear here only after you train and evaluate on your own labelled data. Nothing on this page is pre-filled.</Notice></div>
    </>
  );
}

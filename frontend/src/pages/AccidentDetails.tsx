import { Check, Download, X } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Button, Card, ErrorBox, Input, Label, Notice, PageHeader, SEV_COLOR, SeverityBadge, Spinner, StatusBadge, Td, Th, confText, fmtDate } from "../components/ui";
import { useAuth } from "../hooks/useAuth";
import { useAsync } from "../hooks/useAsync";
import { api, downloadFile, mediaUrl } from "../services/api";

const PALETTE = ["#f2a900", "#5baaeb", "#34bd80", "#ff6363", "#b78cf2"];

function TrajectoryPlot({ id }: { id: number }) {
  const t = useAsync(() => api.tracking(id), [id]);
  if (t.loading) return <Spinner label="Loading tracks..." />;
  if (t.error || !t.data) return <p className="text-sm text-muted">Tracking data unavailable.</p>;
  const tr = Object.entries(t.data.trajectories).filter(([, v]) => v.points.length > 1);
  if (!tr.length) return <p className="text-sm text-muted">No trajectory points stored.</p>;
  const xs = tr.flatMap(([, v]) => v.points.map((p) => p.cx)), ys = tr.flatMap(([, v]) => v.points.map((p) => p.cy));
  const x0 = Math.min(...xs) - 20, x1 = Math.max(...xs) + 20, y0 = Math.min(...ys) - 20, y1 = Math.max(...ys) + 20;
  return (
    <div>
      <svg viewBox={`${x0} ${y0} ${x1 - x0} ${y1 - y0}`} className="h-56 w-full rounded border border-line bg-raised" role="img" aria-label="Vehicle trajectories">
        {tr.map(([k, v], i) => { const c = PALETTE[i % PALETTE.length]; const last = v.points[v.points.length - 1];
          return <g key={k}><polyline fill="none" stroke={c} strokeWidth={Math.max(2, (x1 - x0) / 150)} points={v.points.map((p) => `${p.cx},${p.cy}`).join(" ")} /><circle cx={last.cx} cy={last.cy} r={Math.max(4, (x1 - x0) / 80)} fill={c} /></g>; })}
      </svg>
      <ul className="mt-2 flex flex-wrap gap-3 text-xs text-muted">{tr.map(([k, v], i) => <li key={k} className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-full" style={{ background: PALETTE[i % PALETTE.length] }} />#{k} {v.class} (dot = last position)</li>)}</ul>
    </div>
  );
}

export default function AccidentDetails() {
  const id = Number(useParams().id);
  const { isAdmin } = useAuth();
  const a = useAsync(() => api.accident(id), [id]);
  const [note, setNote] = useState(""); const [busy, setBusy] = useState(false); const [err, setErr] = useState<string | null>(null);
  if (a.loading && !a.data) return <Spinner />;
  if (a.error || !a.data) return <ErrorBox message={a.error ?? "Not found"} />;
  const x = a.data; const shot = x.evidence.find((e) => e.kind === "screenshot"); const clip = x.evidence.find((e) => e.kind === "clip");
  async function decide(s: "verified" | "rejected") {
    setBusy(true); setErr(null);
    try { a.setData(await api.verify(id, s, note)); } catch (e) { setErr(e instanceof Error ? e.message : String(e)); } finally { setBusy(false); }
  }
  return (
    <>
      <PageHeader title={x.accident_uid} subtitle={<>Detected {fmtDate(x.detected_at)} - <Link className="text-brand" to="/history">back to history</Link></>}
        actions={<div className="flex items-center gap-2"><StatusBadge status={x.status} /><Button variant="ghost" onClick={() => downloadFile(`/api/reports/accidents/${x.id}.pdf`, `${x.accident_uid}.pdf`).catch((e) => setErr(String(e.message)))}><Download size={14} />PDF report</Button></div>} />
      {err && <div className="mb-3"><ErrorBox message={err} /></div>}
      <div className="grid gap-4 xl:grid-cols-[1.3fr_1fr]">
        <div className="space-y-4">
          <Card title="Evidence clip" pad={false}>{clip ? <video key={clip.id} controls preload="metadata" className="aspect-video w-full bg-black" src={mediaUrl(`/api/evidence/${clip.id}/file`)} /> : <p className="p-4 text-sm text-muted">No clip stored.</p>}</Card>
          <Card title="Screenshot at detection" pad={false} action={shot && <a className="text-sm font-semibold text-brand" href={mediaUrl(`/api/evidence/${shot.id}/file?download=true`)}>Download</a>}>
            {shot ? <img className="w-full" alt="Accident screenshot" src={mediaUrl(`/api/evidence/${shot.id}/file`)} /> : <p className="p-4 text-sm text-muted">No screenshot.</p>}</Card>
          <Card title="Vehicle trajectories (processed-frame pixels)"><TrajectoryPlot id={x.id} /></Card>
        </div>
        <div className="space-y-4">
          <Card title="Verification">
            <p className="text-sm text-muted">This is an AI suggestion. {x.status === "pending" ? "A person must confirm or reject it." : `Marked ${x.status} on ${fmtDate(x.verified_at)}.`} No emergency service is contacted automatically.</p>
            {x.verification_note && <p className="mt-2 rounded bg-raised p-2 text-sm">Note: {x.verification_note}</p>}
            {isAdmin ? <div className="mt-3 space-y-3"><Label text="Note (optional)"><Input value={note} maxLength={1000} onChange={(e) => setNote(e.target.value)} placeholder="e.g. confirmed on CCTV, false alarm - parked cars" /></Label>
              <div className="flex gap-2"><Button loading={busy} onClick={() => decide("verified")}><Check size={14} />Verify accident</Button><Button variant="ghost" loading={busy} onClick={() => decide("rejected")}><X size={14} />Reject (false alarm)</Button></div></div>
              : <p className="mt-3 text-sm text-muted">Only administrators can verify or reject.</p>}
          </Card>
          <Card title="Detection">
            <table className="w-full text-sm"><tbody>
              {[["Camera", x.camera_name ?? "-"], ["Source", x.video_name ?? "live stream"], ["Time in source", `${x.event_time_s.toFixed(1)} s (frame ${x.frame_index})`], ["Engine", x.detector],
                ["Confidence", `${confText(x.confidence)} - ${x.confidence_source.replace("_", " ")}`], ["Rule score", x.rule_score.toFixed(2)], ["Temporal model probability", x.model_probability == null ? "n/a (no trained model)" : x.model_probability.toFixed(2)],
                ["Vehicles", x.involved_track_ids.map((i, k) => `#${i} ${x.involved_classes[k] ?? ""}`).join(", ")]].map(([k, v]) => <tr key={k} className="border-b border-line last:border-0"><td className="py-2 pr-3 text-muted">{k}</td><td className="py-2 text-right font-medium">{v}</td></tr>)}</tbody></table>
          </Card>
          {x.severity && <Card title={<span className="flex items-center gap-2">Visual severity <SeverityBadge severity={x.severity.severity} /></span>}>
            <p className="text-sm">Method: <b>{x.severity.method}</b> ({x.severity.model_version}) - confidence: <b>{confText(x.severity.confidence)}</b>{x.severity.confidence == null && " (heuristic - none reported)"}</p>
            {x.severity.probabilities && <div className="mt-2 space-y-1">{Object.entries(x.severity.probabilities).map(([k, v]) => <div key={k} className="flex items-center gap-2 text-xs"><span className="w-16 capitalize">{k}</span><div className="h-2 flex-1 rounded bg-raised"><div className="h-full rounded" style={{ width: `${v * 100}%`, background: SEV_COLOR[k as keyof typeof SEV_COLOR] }} /></div><span className="w-10 text-right">{(v * 100).toFixed(0)}%</span></div>)}</div>}
            <table className="mt-3 w-full text-xs"><thead><tr><Th className="!px-0">Feature</Th><Th className="!px-0 text-right">Value</Th></tr></thead><tbody>{Object.entries(x.severity.features).map(([k, v]) => <tr key={k} className="border-t border-line"><Td className="!px-0 !py-1.5 text-muted">{k}</Td><Td className="!px-0 !py-1.5 text-right">{v.toFixed(3)}</Td></tr>)}</tbody></table>
            <div className="mt-3"><Notice>{x.severity.note}</Notice></div></Card>}
        </div>
      </div>
    </>
  );
}

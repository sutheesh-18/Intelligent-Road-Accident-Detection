import { Radio, Square } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Button, Card, Empty, ErrorBox, Input, Label, Notice, PageHeader, Select, SeverityBadge, StatusBadge, confText } from "../components/ui";
import { useAsync, usePolling } from "../hooks/useAsync";
import { api, mediaUrl } from "../services/api";

export default function LiveMonitoring() {
  const cams = useAsync(() => api.cameras(), []);
  const live = useAsync(() => api.liveJob(), []);
  const alerts = useAsync(() => api.alerts({ page_size: 6 }), []);
  const [camId, setCamId] = useState<string>("");
  const [source, setSource] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const job = live.data;
  const active = !!job && (job.status === "running" || job.status === "queued");
  usePolling(() => { live.reload(true); alerts.reload(true); }, 2500);

  const cam = cams.data?.find((c) => String(c.id) === camId);
  async function start() {
    setBusy(true); setErr(null);
    try { await api.startLive({ camera_id: camId ? Number(camId) : undefined, source: source.trim() || undefined }); await live.reload(true); }
    catch (e) { setErr(e instanceof Error ? e.message : String(e)); } finally { setBusy(false); }
  }
  async function stop() {
    setBusy(true);
    try { await api.stopLive(job?.id); await live.reload(true); } catch (e) { setErr(e instanceof Error ? e.message : String(e)); } finally { setBusy(false); }
  }
  return (
    <>
      <PageHeader title="Live Monitoring" subtitle="Real-time detection on the webcam of the computer running the backend, or on a CCTV / IP-camera stream URL (RTSP / HTTP)." />
      <div className="grid gap-4 xl:grid-cols-[1fr_340px]">
        <Card title={<span className="flex items-center gap-2">{active && <Radio size={15} className="animate-pulse text-severe" />}Live view</span>} pad={false}>
          <div className="relative aspect-video w-full bg-black">
            {active && job ? <img key={job.id} src={mediaUrl(`/api/detection/stream/${job.id}`)} alt="Annotated live stream" className="h-full w-full object-contain" />
              : <div className="grid h-full place-items-center text-sm text-[#8da0bd]">{job?.status === "failed" ? "Stream stopped" : "No active session"}</div>}
          </div>
          {job && (
            <div className="flex flex-wrap items-center gap-x-6 gap-y-1 border-t border-line px-4 py-2.5 text-sm">
              <StatusBadge status={job.status} /><span>FPS <b>{job.fps.toFixed(1)}</b></span><span>Latency <b>{job.avg_latency_ms.toFixed(0)} ms</b></span>
              <span>Frames <b>{job.processed_frames}</b></span><span>Accidents flagged <b>{job.accidents_found}</b></span>
            </div>)}
          {job?.status === "failed" && job.error && <div className="p-4"><ErrorBox message={job.error} /></div>}
        </Card>
        <div className="space-y-4">
          <Card title="Source">
            <div className="space-y-3">
              <Label text="Camera"><Select value={camId} onChange={(e) => setCamId(e.target.value)} disabled={active}>
                <option value="">Local webcam (index 0)</option>
                {cams.data?.filter((c) => c.source_type !== "upload" && c.is_active).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</Select></Label>
              <Label text="Override source (webcam index or rtsp:// / http:// URL)"><Input value={source} onChange={(e) => setSource(e.target.value)} placeholder={cam?.source_url ?? "0  or  rtsp://user:pass@host/stream"} disabled={active} /></Label>
              {err && <ErrorBox message={err} />}
              {active ? <Button variant="danger" className="w-full" onClick={stop} loading={busy}><Square size={14} />Stop monitoring</Button>
                : <Button className="w-full" onClick={start} loading={busy}><Radio size={14} />Start monitoring</Button>}
              <Notice>Webcam access happens on the <b>server</b> machine. A browser-only camera is not used. Only one detection job runs at a time to protect the CPU.</Notice>
            </div>
          </Card>
          <Card title="Latest alerts" pad={false}>
            {!alerts.data?.items.length ? <Empty title="No alerts yet" /> : <ul className="divide-y divide-line">
              {alerts.data.items.map((a) => (
                <li key={a.id} className="flex items-center justify-between gap-2 px-4 py-2.5 text-sm">
                  <div><Link to={`/accidents/${a.accident_id}`} className="font-semibold text-brand">{a.accident_uid}</Link><div className="text-xs text-muted">{a.camera_name} - {confText(a.confidence)}</div></div>
                  <div className="flex flex-col items-end gap-1"><SeverityBadge severity={a.severity} /><StatusBadge status={a.status} /></div></li>))}</ul>}
          </Card>
        </div>
      </div>
    </>
  );
}

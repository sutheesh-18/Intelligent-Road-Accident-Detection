import { Ban } from "lucide-react";
import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Button, Card, Empty, ErrorBox, Notice, PageHeader, ProgressBar, SeverityBadge, Spinner, Stat, StatusBadge, Td, Th, confText, cx, fmtDate } from "../components/ui";
import { useAsync, usePolling } from "../hooks/useAsync";
import { api, mediaUrl } from "../services/api";

export default function VideoAnalysis() {
  const [sp, setSp] = useSearchParams();
  const jobs = useAsync(() => api.jobs({ page_size: 50 }), []);
  const sel = Number(sp.get("job")) || jobs.data?.items.find((j) => j.source_type === "video")?.id || null;
  const job = useAsync(() => (sel ? api.job(sel) : Promise.resolve(null)), [sel]);
  const acc = useAsync(() => (sel ? api.accidents({ job_id: sel, page_size: 50 }) : Promise.resolve(null)), [sel, job.data?.status]);
  const running = !!jobs.data?.items.some((j) => j.status === "running" || j.status === "queued");
  usePolling(() => { jobs.reload(true); job.reload(true); }, 1500, running);
  const j = job.data; const sm = j?.summary;
  const [err, setErr] = useState<string | null>(null);
  return (
    <>
      <PageHeader title="Video Analysis" subtitle="Processing status, throughput and results for each detection job." />
      <div className="grid gap-4 xl:grid-cols-[340px_1fr]">
        <Card title="Jobs" pad={false}>
          {jobs.loading && !jobs.data ? <Spinner /> : !jobs.data?.items.length ? <Empty title="No jobs yet">Upload a video and press Analyze.</Empty> : (
            <ul className="max-h-[70vh] divide-y divide-line overflow-y-auto">{jobs.data.items.map((x) => (
              <li key={x.id}><button onClick={() => setSp({ job: String(x.id) })} className={cx("w-full px-4 py-3 text-left hover:bg-raised", x.id === sel && "bg-brand/10")}>
                <div className="flex items-center justify-between gap-2"><span className="truncate text-sm font-semibold">#{x.id} {x.video_name ?? x.camera_name ?? x.source_type}</span><StatusBadge status={x.status} /></div>
                {(x.status === "running" || x.status === "queued") && <div className="mt-2"><ProgressBar value={x.progress} /></div>}
                <div className="mt-1 text-xs text-muted">{fmtDate(x.created_at)} - {x.accidents_found} accident(s)</div></button></li>))}</ul>)}
        </Card>
        <div className="space-y-4">
          {err && <ErrorBox message={err} />}
          {!sel ? <Card><Empty title="Select a job" /></Card> : job.loading && !j ? <Spinner /> : job.error ? <ErrorBox message={job.error} /> : j && (
            <>
              <Card title={`Job #${j.id} - ${j.video_name ?? j.source_type}`} action={(j.status === "running" || j.status === "queued") &&
                <Button variant="ghost" className="!py-1" onClick={async () => { try { await api.cancelJob(j.id); job.reload(true); } catch (e) { setErr(e instanceof Error ? e.message : String(e)); } }}><Ban size={14} />Cancel</Button>}>
                <div className="flex items-center gap-3"><StatusBadge status={j.status} /><div className="flex-1"><ProgressBar value={j.progress} /></div><span className="text-sm font-semibold">{Math.round(j.progress * 100)}%</span></div>
                {j.error && <div className="mt-3"><ErrorBox message={j.error} /></div>}
                <div className="mt-4 grid grid-cols-2 gap-3 md:grid-cols-4">
                  <Stat label="Processing FPS" value={j.fps ? j.fps.toFixed(1) : "-"} /><Stat label="Detector latency" value={j.avg_latency_ms ? `${j.avg_latency_ms.toFixed(0)} ms` : "-"} hint={sm?.latency_ms_p95 ? `p95 ${sm.latency_ms_p95} ms` : undefined} />
                  <Stat label="Frames processed" value={j.processed_frames} hint={j.total_frames ? `of ${j.total_frames} source frames` : undefined} /><Stat label="Accidents flagged" value={j.accidents_found} tone={j.accidents_found ? "severe" : "ok"} />
                </div>
                {sm?.engine_mode && <p className="mt-3 text-xs text-muted">Engine: <b>{sm.engine_mode}</b> - trained accident model {sm.accident_model_loaded ? "loaded" : "not available"} - severity via <b>{sm.severity_method}</b> - frame step {sm.frame_stride} - {sm.processing_size?.join("x")} px</p>}
              </Card>
              {sm?.annotated_video && <Card title="Annotated video" pad={false}><video src={mediaUrl(`/api/detection/jobs/${j.id}/annotated`)} controls className="aspect-video w-full bg-black" /></Card>}
              {!!sm?.preview_frames?.length && <Card title="Sampled frames (boxes, class, confidence, track ID)"><div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
                {sm.preview_frames.map((f) => <img key={f} loading="lazy" className="w-full rounded border border-line" alt={`Annotated sample ${f}`} src={mediaUrl(`/api/detection/jobs/${j.id}/preview/${f}`)} />)}</div></Card>}
              <Card title="Accidents flagged in this job" pad={false}>
                {!acc.data?.items.length ? <Empty title={j.status === "completed" ? "No accidents flagged" : "None yet"}>{j.status === "completed" && "No suspected accident met the detection criteria in this video."}</Empty> : (
                  <div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr className="border-b border-line"><Th>ID</Th><Th>Video time</Th><Th>Severity</Th><Th>Confidence</Th><Th>Status</Th></tr></thead><tbody>
                    {acc.data.items.map((a) => <tr key={a.id} className="border-b border-line last:border-0"><Td><Link className="font-semibold text-brand" to={`/accidents/${a.id}`}>{a.accident_uid}</Link></Td><Td>{a.event_time_s.toFixed(1)} s</Td>
                      <Td><SeverityBadge severity={a.severity?.severity} /></Td><Td>{confText(a.confidence)}</Td><Td><StatusBadge status={a.status} /></Td></tr>)}</tbody></table></div>)}
              </Card>
              {j.status === "completed" && <Notice>Absence of a flagged accident does not prove none happened - the detector can miss events (see Reports for measured accuracy).</Notice>}
            </>)}
        </div>
      </div>
    </>
  );
}

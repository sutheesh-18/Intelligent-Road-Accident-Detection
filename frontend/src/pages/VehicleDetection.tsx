import { useMemo, useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Card, Empty, ErrorBox, Label, PageHeader, Select, Spinner, Stat, Td, Th, fmtDate } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { api, mediaUrl } from "../services/api";

export default function VehicleDetection() {
  const jobs = useAsync(() => api.jobs({ status: "completed", page_size: 50 }), []);
  const [sel, setSel] = useState<number | null>(null);
  const [sort, setSort] = useState<"first_t" | "frames" | "mean_conf">("first_t");
  const list = jobs.data?.items ?? [];
  const j = list.find((x) => x.id === (sel ?? list[0]?.id));
  const sm = j?.summary;
  const tracks = useMemo(() => [...(sm?.tracks ?? [])].sort((a, b) => (sort === "first_t" ? a.first_t - b.first_t : b[sort] - a[sort])), [sm, sort]);
  const chart = Object.keys(sm?.vehicles_by_class ?? {}).map((k) => ({ name: k, vehicles: sm!.vehicles_by_class![k], detections: sm!.detections_by_class?.[k] ?? 0 }));
  if (jobs.loading) return <Spinner />;
  if (jobs.error) return <ErrorBox message={jobs.error} onRetry={() => jobs.reload()} />;
  return (
    <>
      <PageHeader title="Vehicle Detection" subtitle="YOLO detections (car, motorcycle, bus, truck) with ByteTrack IDs, per completed job." />
      {!j ? <Card><Empty title="No completed jobs">Run an analysis first.</Empty></Card> : (
        <div className="space-y-4">
          <div className="max-w-md"><Label text="Job"><Select value={j.id} onChange={(e) => setSel(Number(e.target.value))}>
            {list.map((x) => <option key={x.id} value={x.id}>#{x.id} - {x.video_name ?? x.source_type} ({fmtDate(x.created_at)})</option>)}</Select></Label></div>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <Stat label="Unique vehicles" value={sm?.unique_vehicles ?? 0} hint="distinct ByteTrack IDs" /><Stat label="Mean track confidence" value={sm?.mean_track_confidence ? sm.mean_track_confidence.toFixed(2) : "-"} />
            <Stat label="Processing FPS" value={sm?.processing_fps ?? "-"} /><Stat label="Latency (mean / p95)" value={sm ? `${sm.latency_ms_mean} / ${sm.latency_ms_p95} ms` : "-"} />
          </div>
          <div className="grid gap-4 xl:grid-cols-[360px_1fr]">
            <Card title="By class">{!chart.length ? <Empty title="No vehicles detected" >The pretrained model may miss unusual camera angles; try a larger image size or fine-tune (see docs).</Empty> :
              <div className="h-60"><ResponsiveContainer><BarChart data={chart} margin={{ left: -20 }}><CartesianGrid stroke="rgb(var(--line))" strokeDasharray="3 3" />
                <XAxis dataKey="name" tick={{ fontSize: 12, fill: "rgb(var(--muted))" }} /><YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "rgb(var(--muted))" }} />
                <Tooltip contentStyle={{ background: "rgb(var(--panel))", border: "1px solid rgb(var(--line))", fontSize: 12 }} />
                <Bar isAnimationActive={false} dataKey="vehicles" name="Unique vehicles" fill="rgb(var(--brand))" radius={3} /><Bar isAnimationActive={false} dataKey="detections" name="Frame detections" fill="rgb(var(--minor))" radius={3} /></BarChart></ResponsiveContainer></div>}</Card>
            <Card title="Sampled frames">{!sm?.preview_frames?.length ? <Empty title="No sampled frames" /> : <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {sm.preview_frames.map((f) => <img key={f} loading="lazy" className="w-full rounded border border-line" alt={`Detections ${f}`} src={mediaUrl(`/api/detection/jobs/${j.id}/preview/${f}`)} />)}</div>}</Card>
          </div>
          <Card title={`Tracked vehicles (${tracks.length}${(sm?.unique_vehicles ?? 0) > tracks.length ? `, first ${tracks.length} shown` : ""})`} pad={false}
            action={<Select className="!w-auto !py-1" value={sort} onChange={(e) => setSort(e.target.value as typeof sort)} aria-label="Sort tracks"><option value="first_t">By first seen</option><option value="frames">By frames seen</option><option value="mean_conf">By confidence</option></Select>}>
            {!tracks.length ? <Empty title="No tracks" /> : <div className="max-h-96 overflow-auto"><table className="w-full text-sm"><thead className="sticky top-0 bg-panel"><tr className="border-b border-line"><Th>Track ID</Th><Th>Class</Th><Th>First seen</Th><Th>Last seen</Th><Th>Frames</Th><Th>Mean conf.</Th></tr></thead><tbody>
              {tracks.map((t) => <tr key={t.id} className="border-b border-line last:border-0"><Td>#{t.id}</Td><Td className="capitalize">{t.cls}</Td><Td>{t.first_t.toFixed(1)} s</Td><Td>{t.last_t.toFixed(1)} s</Td><Td>{t.frames}</Td><Td>{t.mean_conf.toFixed(2)}</Td></tr>)}</tbody></table></div>}
          </Card>
        </div>)}
    </>
  );
}

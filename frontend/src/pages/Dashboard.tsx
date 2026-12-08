import { Link } from "react-router-dom";
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Legend, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Card, Empty, ErrorBox, PageHeader, SEV_COLOR, SeverityBadge, Spinner, Stat, StatusBadge, Td, Th, confText, fmtDate } from "../components/ui";
import { useAsync, usePolling } from "../hooks/useAsync";
import { api } from "../services/api";

const tip = { contentStyle: { background: "rgb(var(--panel))", border: "1px solid rgb(var(--line))", borderRadius: 6, fontSize: 12 } };

export default function Dashboard() {
  const s = useAsync(() => api.stats(), []);
  const ml = useAsync(() => api.mlStatus(), []);
  usePolling(() => s.reload(true), 10000);
  if (s.loading && !s.data) return <Spinner />;
  if (s.error && !s.data) return <ErrorBox message={s.error} onRetry={() => s.reload()} />;
  const d = s.data!;
  const sevData = (["minor", "moderate", "severe"] as const).map((k) => ({ name: k, value: d.severity[k] }));
  const classData = Object.entries(d.detection.vehicles_by_class).map(([name, value]) => ({ name, value }));
  return (
    <>
      <PageHeader title="Dashboard" subtitle="Overview of processed video, suspected accidents and the review queue."
        actions={ml.data && <span className="rounded border border-line bg-panel px-3 py-1.5 text-xs text-muted">Engine: <b className="text-ink">{ml.data.accident_model.available ? "trained CNN-LSTM + rules" : "rule-based kinematics"}</b></span>} />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <Stat label="Videos processed" value={d.videos_processed} hint={`${d.total_videos} uploaded`} />
        <Stat label="Accidents detected" value={d.total_accidents} hint="suspected, AI-flagged" tone="severe" />
        <Stat label="Minor" value={d.severity.minor} tone="minor" hint="visual severity" />
        <Stat label="Moderate" value={d.severity.moderate} tone="moderate" hint="visual severity" />
        <Stat label="Severe (predicted)" value={d.severity.severe} tone="severe" hint="visual severity" />
        <Stat label="Pending verification" value={d.pending_verification} tone={d.pending_verification ? "moderate" : "ok"} hint={`${d.verified} verified / ${d.rejected} rejected`} />
      </div>
      <div className="mt-4 grid gap-4 xl:grid-cols-3">
        <Card title="Accident trend - last 30 days" className="xl:col-span-2">
          {d.total_accidents === 0 ? <Empty title="No accidents detected yet">Upload a video or start live monitoring. Nothing is simulated - this chart only shows real detections.</Empty> : (
            <div className="h-64"><ResponsiveContainer>
              <AreaChart data={d.trend} margin={{ left: -20, right: 8, top: 8 }}>
                <CartesianGrid stroke="rgb(var(--line))" strokeDasharray="3 3" />
                <XAxis dataKey="date" tickFormatter={(v) => v.slice(5)} tick={{ fontSize: 11, fill: "rgb(var(--muted))" }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "rgb(var(--muted))" }} />
                <Tooltip {...tip} /><Legend wrapperStyle={{ fontSize: 12 }} />
                {(["minor", "moderate", "severe"] as const).map((k) => <Area isAnimationActive={false} key={k} type="monotone" dataKey={k} stackId="1" stroke={SEV_COLOR[k]} fill={SEV_COLOR[k]} fillOpacity={0.35} />)}
              </AreaChart></ResponsiveContainer></div>)}
        </Card>
        <Card title="Severity distribution">
          {d.total_accidents === 0 ? <Empty title="No data" /> : (
            <div className="h-64"><ResponsiveContainer><PieChart>
              <Pie isAnimationActive={false} data={sevData} dataKey="value" nameKey="name" innerRadius={50} outerRadius={80} paddingAngle={2}>{sevData.map((e) => <Cell key={e.name} fill={SEV_COLOR[e.name]} />)}</Pie>
              <Tooltip {...tip} /><Legend wrapperStyle={{ fontSize: 12 }} /></PieChart></ResponsiveContainer></div>)}
        </Card>
      </div>
      <div className="mt-4 grid gap-4 xl:grid-cols-3">
        <Card title="Detection statistics">
          <dl className="grid grid-cols-2 gap-3 text-sm">
            <div><dt className="text-muted">Jobs completed</dt><dd className="text-lg font-bold">{d.detection.jobs_completed}</dd></div>
            <div><dt className="text-muted">Vehicles tracked</dt><dd className="text-lg font-bold">{d.detection.unique_vehicles}</dd></div>
            <div><dt className="text-muted">Mean processing FPS</dt><dd className="text-lg font-bold">{d.detection.avg_fps || "-"}</dd></div>
            <div><dt className="text-muted">Mean latency</dt><dd className="text-lg font-bold">{d.detection.avg_latency_ms ? `${d.detection.avg_latency_ms} ms` : "-"}</dd></div>
          </dl>
          {classData.length > 0 && <div className="mt-3 h-36"><ResponsiveContainer><BarChart data={classData} layout="vertical" margin={{ left: 10 }}>
            <XAxis type="number" hide /><YAxis type="category" dataKey="name" width={80} tick={{ fontSize: 12, fill: "rgb(var(--muted))" }} />
            <Tooltip {...tip} /><Bar isAnimationActive={false} dataKey="value" fill="rgb(var(--brand))" radius={3} /></BarChart></ResponsiveContainer></div>}
        </Card>
        <Card title="Recent accident records" className="xl:col-span-2" pad={false} action={<Link className="text-sm font-semibold text-brand" to="/history">View all</Link>}>
          {d.recent_accidents.length === 0 ? <Empty title="No records yet" /> : (
            <div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr className="border-b border-line"><Th>ID</Th><Th>Detected</Th><Th>Severity</Th><Th>Conf.</Th><Th>Status</Th></tr></thead>
              <tbody>{d.recent_accidents.map((a) => (
                <tr key={a.id} className="border-b border-line last:border-0 hover:bg-raised"><Td><Link className="font-semibold text-brand" to={`/accidents/${a.id}`}>{a.accident_uid}</Link></Td>
                  <Td>{fmtDate(a.detected_at)}</Td><Td><SeverityBadge severity={a.severity?.severity} /></Td><Td>{confText(a.confidence)}</Td><Td><StatusBadge status={a.status} /></Td></tr>))}</tbody></table></div>)}
        </Card>
      </div>
    </>
  );
}

import { ArrowDown, ArrowUp, Search } from "lucide-react";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Button, Card, Empty, ErrorBox, Input, Label, PageHeader, Pager, Select, SeverityBadge, Spinner, StatusBadge, Td, Th, confText, fmtDate } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { api, type AccidentFilters } from "../services/api";

export default function AccidentHistory() {
  const nav = useNavigate();
  const cams = useAsync(() => api.cameras(), []);
  const [f, setF] = useState<AccidentFilters>({ sort_by: "detected_at", order: "desc", page: 1, page_size: 15 });
  const [q, setQ] = useState("");
  const res = useAsync(() => api.accidents(f), [JSON.stringify(f)]);
  const set = (p: Partial<AccidentFilters>) => setF((x) => ({ ...x, ...p, page: p.page ?? 1 }));
  const sortBy = (col: string) => set({ sort_by: col, order: f.sort_by === col && f.order === "desc" ? "asc" : "desc" });
  const Sort = ({ col, children }: { col: string; children: string }) => (
    <Th><button className="inline-flex items-center gap-1 uppercase" onClick={() => sortBy(col)}>{children}{f.sort_by === col && (f.order === "asc" ? <ArrowUp size={12} /> : <ArrowDown size={12} />)}</button></Th>);
  return (
    <>
      <PageHeader title="Accident History" subtitle="Search, filter and sort every AI-flagged incident. Select a row for the evidence and verification." />
      <Card className="mb-4">
        <form className="grid gap-3 sm:grid-cols-2 lg:grid-cols-6" onSubmit={(e) => { e.preventDefault(); set({ q }); }}>
          <div className="lg:col-span-2"><Label text="Search (ID, camera, video)"><div className="flex gap-2"><Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="ACC-2026..." /><Button type="submit" variant="ghost" aria-label="Search"><Search size={15} /></Button></div></Label></div>
          <Label text="Severity"><Select value={f.severity ?? ""} onChange={(e) => set({ severity: e.target.value as AccidentFilters["severity"] })}><option value="">All</option><option value="minor">Minor</option><option value="moderate">Moderate</option><option value="severe">Severe</option></Select></Label>
          <Label text="Status"><Select value={f.status ?? ""} onChange={(e) => set({ status: e.target.value as AccidentFilters["status"] })}><option value="">All</option><option value="pending">Pending</option><option value="verified">Verified</option><option value="rejected">Rejected</option></Select></Label>
          <Label text="From"><Input type="date" value={f.date_from ?? ""} onChange={(e) => set({ date_from: e.target.value })} /></Label>
          <Label text="To"><Input type="date" value={f.date_to ?? ""} onChange={(e) => set({ date_to: e.target.value })} /></Label>
          <Label text="Camera"><Select value={f.camera_id ?? ""} onChange={(e) => set({ camera_id: e.target.value ? Number(e.target.value) : "" })}><option value="">All</option>{cams.data?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</Select></Label>
          <div className="flex items-end"><Button type="button" variant="ghost" onClick={() => { setQ(""); setF({ sort_by: "detected_at", order: "desc", page: 1, page_size: 15 }); }}>Reset filters</Button></div>
        </form>
      </Card>
      <Card pad={false}>
        {res.loading && !res.data ? <Spinner /> : res.error ? <div className="p-4"><ErrorBox message={res.error} onRetry={() => res.reload()} /></div> : !res.data?.items.length ? <Empty title="No matching accidents" /> : (
          <>
            <div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr className="border-b border-line"><Sort col="id">ID</Sort><Sort col="detected_at">Detected</Sort><Th>Camera / video</Th><Th>Vehicles</Th><Sort col="confidence">Confidence</Sort><Th>Severity</Th><Sort col="status">Status</Sort></tr></thead><tbody>
              {res.data.items.map((a) => (
                <tr key={a.id} tabIndex={0} onKeyDown={(e) => e.key === "Enter" && nav(`/accidents/${a.id}`)} onClick={() => nav(`/accidents/${a.id}`)} className="cursor-pointer border-b border-line last:border-0 hover:bg-raised">
                  <Td className="font-semibold text-brand">{a.accident_uid}</Td><Td>{fmtDate(a.detected_at)}</Td><Td>{a.camera_name}<div className="text-xs text-muted">{a.video_name ?? "live stream"} @ {a.event_time_s.toFixed(1)}s</div></Td>
                  <Td className="capitalize">{a.involved_classes.join(", ")}</Td><Td>{confText(a.confidence)}</Td><Td><SeverityBadge severity={a.severity?.severity} /></Td><Td><StatusBadge status={a.status} /></Td></tr>))}</tbody></table></div>
            <Pager page={res.data.page} pageSize={res.data.page_size} total={res.data.total} onChange={(p) => set({ page: p })} />
          </>)}
      </Card>
    </>
  );
}

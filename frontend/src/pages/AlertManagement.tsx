import { Check, X } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Button, Card, Empty, ErrorBox, PageHeader, Pager, SeverityBadge, Spinner, StatusBadge, confText, cx, fmtDate } from "../components/ui";
import { useAuth } from "../hooks/useAuth";
import { useAsync, usePolling } from "../hooks/useAsync";
import { api, mediaUrl } from "../services/api";

const TABS = [["pending", "Pending"], ["verified", "Verified"], ["rejected", "Rejected"], ["", "All"]] as const;

export default function AlertManagement() {
  const { isAdmin } = useAuth();
  const [tab, setTab] = useState<string>("pending"); const [page, setPage] = useState(1);
  const [err, setErr] = useState<string | null>(null); const [busy, setBusy] = useState<number | null>(null);
  const res = useAsync(() => api.alerts({ status: tab, page, page_size: 10 }), [tab, page]);
  usePolling(() => res.reload(true), 5000);
  async function decide(accId: number, s: "verified" | "rejected") {
    setBusy(accId); setErr(null);
    try { await api.verify(accId, s); await res.reload(true); } catch (e) { setErr(e instanceof Error ? e.message : String(e)); } finally { setBusy(null); }
  }
  return (
    <>
      <PageHeader title="Alert Management" subtitle="Every suspected accident raises an alert. Administrators verify or reject it; nothing is escalated automatically." />
      <div className="mb-4 flex gap-1 border-b border-line" role="tablist">{TABS.map(([v, l]) => (
        <button key={l} role="tab" aria-selected={tab === v} onClick={() => { setTab(v); setPage(1); }} className={cx("-mb-px border-b-2 px-4 py-2 text-sm font-semibold", tab === v ? "border-brand text-brand" : "border-transparent text-muted hover:text-ink")}>{l}</button>))}</div>
      {err && <div className="mb-3"><ErrorBox message={err} /></div>}
      {res.loading && !res.data ? <Spinner /> : res.error ? <ErrorBox message={res.error} onRetry={() => res.reload()} /> : !res.data?.items.length ? <Card><Empty title="No alerts in this view" /></Card> : (
        <Card pad={false}><ul className="divide-y divide-line">{res.data.items.map((a) => (
          <li key={a.id} className="flex flex-col gap-3 p-4 sm:flex-row">
            <div className="aspect-video w-full shrink-0 overflow-hidden rounded bg-black sm:w-56">{a.screenshot_evidence_id && <img loading="lazy" alt="Evidence" className="h-full w-full object-cover" src={mediaUrl(`/api/evidence/${a.screenshot_evidence_id}/file`)} />}</div>
            <div className="min-w-0 flex-1 text-sm">
              <div className="flex flex-wrap items-center gap-2"><b>{a.alert_uid}</b><SeverityBadge severity={a.severity} /><StatusBadge status={a.status} /></div>
              <p className="mt-1.5">{a.message}</p>
              <p className="mt-1 text-xs text-muted">Accident <Link className="font-semibold text-brand" to={`/accidents/${a.accident_id}`}>{a.accident_uid}</Link> - camera {a.camera_name ?? "-"} - video time {a.event_time_s.toFixed(1)}s - confidence {confText(a.confidence)} ({a.confidence_source.replace("_", " ")}) - {fmtDate(a.created_at)}</p>
              <div className="mt-2 flex flex-wrap gap-2">
                <Link to={`/accidents/${a.accident_id}`}><Button variant="ghost" className="!py-1">Open evidence</Button></Link>
                {isAdmin && a.status === "pending" && <><Button className="!py-1" loading={busy === a.accident_id} onClick={() => decide(a.accident_id, "verified")}><Check size={13} />Verify</Button>
                  <Button variant="ghost" className="!py-1" loading={busy === a.accident_id} onClick={() => decide(a.accident_id, "rejected")}><X size={13} />Reject</Button></>}
              </div></div></li>))}</ul>
          <Pager page={res.data.page} pageSize={res.data.page_size} total={res.data.total} onChange={setPage} /></Card>)}
    </>
  );
}

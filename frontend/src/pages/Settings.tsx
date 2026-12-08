import { useEffect, useState } from "react";
import { Button, Card, ErrorBox, Input, Label, Notice, PageHeader, Select, Spinner, StatusBadge, Td, Th } from "../components/ui";
import { useAuth } from "../hooks/useAuth";
import { useAsync } from "../hooks/useAsync";
import { useTheme } from "../hooks/useTheme";
import { api } from "../services/api";
import type { RuntimeParams } from "../services/types";

const NUM: [keyof RuntimeParams, string, number, number, number][] = [
  ["imgsz", "Detector image size (px)", 160, 1280, 32], ["conf", "Min. detection confidence", 0.05, 0.95, 0.05], ["iou", "NMS IoU", 0.1, 0.95, 0.05],
  ["frame_stride", "Process every Nth frame", 1, 30, 1], ["max_width", "Resize frames to width (px)", 320, 1920, 32],
  ["accident_threshold", "Accident rule threshold", 0.1, 0.99, 0.01], ["confirm_s", "Evidence must persist (s)", 0, 3, 0.1], ["cooldown_s", "Cool-down between events (s)", 1, 120, 1],
  ["clip_pre_s", "Clip seconds before", 0.5, 15, 0.5], ["clip_post_s", "Clip seconds after", 0.5, 15, 0.5],
];

export default function Settings() {
  const { isAdmin, user } = useAuth();
  const { dark, toggle } = useTheme();
  const rt = useAsync(() => api.runtime(), []); const cams = useAsync(() => api.cameras(), []);
  const health = useAsync(() => api.health(), []); const ml = useAsync(() => api.mlStatus(), []);
  const users = useAsync(() => (isAdmin ? api.users() : Promise.resolve([])), [isAdmin]);
  const [form, setForm] = useState<RuntimeParams | null>(null);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null); const [busy, setBusy] = useState(false);
  const [cam, setCam] = useState({ name: "", location: "", source_type: "cctv" as "cctv" | "webcam", source_url: "" });
  useEffect(() => { if (rt.data) setForm(rt.data); }, [rt.data]);
  async function save() {
    if (!form) return; setBusy(true); setMsg(null);
    try { setForm(await api.saveRuntime(form)); setMsg({ ok: true, text: "Saved. New jobs use these values." }); } catch (e) { setMsg({ ok: false, text: e instanceof Error ? e.message : String(e) }); } finally { setBusy(false); }
  }
  async function addCamera() {
    setMsg(null);
    try { await api.createCamera(cam); setCam({ name: "", location: "", source_type: "cctv", source_url: "" }); cams.reload(true); } catch (e) { setMsg({ ok: false, text: e instanceof Error ? e.message : String(e) }); }
  }
  return (
    <>
      <PageHeader title="Settings" subtitle={isAdmin ? "Tune detection for your hardware and cameras." : "Read-only for operators - ask an administrator to change detection settings."} />
      {msg && <div className="mb-3">{msg.ok ? <Notice>{msg.text}</Notice> : <ErrorBox message={msg.text} />}</div>}
      <div className="grid gap-4 xl:grid-cols-3">
        <Card title="Detection & performance" className="xl:col-span-2">
          {!form ? <Spinner /> : <>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {NUM.map(([k, label, min, max, step]) => <Label key={k} text={label}><Input type="number" min={min} max={max} step={step} disabled={!isAdmin} value={form[k] as number} onChange={(e) => setForm({ ...form, [k]: Number(e.target.value) })} /></Label>)}
              <Label text="Accident decision mode"><Select disabled={!isAdmin} value={form.decision_mode} onChange={(e) => setForm({ ...form, decision_mode: e.target.value as RuntimeParams["decision_mode"] })}><option value="auto">Auto (hybrid if a trained model exists)</option><option value="rules">Rules only</option><option value="hybrid">Rules + trained model</option><option value="model">Trained model only</option></Select></Label>
              <Label text="Device"><Select disabled={!isAdmin} value={form.device} onChange={(e) => setForm({ ...form, device: e.target.value as RuntimeParams["device"] })}><option value="cpu">CPU</option><option value="auto">Auto (GPU if available)</option><option value="cuda">CUDA GPU</option></Select></Label>
              <label className="flex items-center gap-2 pt-5 text-sm"><input type="checkbox" disabled={!isAdmin} checked={form.save_annotated_video} onChange={(e) => setForm({ ...form, save_annotated_video: e.target.checked })} />Save annotated video by default</label>
            </div>
            {isAdmin && <Button className="mt-4" loading={busy} onClick={save}>Save settings</Button>}
            <p className="mt-3 text-xs text-muted">Tip for 8 GB / integrated graphics: image size 320-416, process every 2nd-3rd frame, width 640.</p></>}
        </Card>
        <div className="space-y-4">
          <Card title="Appearance"><Button variant="ghost" onClick={toggle}>Switch to {dark ? "light" : "dark"} theme</Button></Card>
          <Card title="System">{health.data && <dl className="space-y-1 text-sm">{[["Status", health.data.status], ["Database", `${health.data.database} (${health.data.database_backend})`], ["Environment", health.data.environment], ["Free storage", health.data.storage_free_gb == null ? "-" : `${health.data.storage_free_gb} GB`], ["PyTorch", ml.data?.torch ?? "-"], ["Signed in as", `${user?.username} (${user?.role})`]].map(([k, v]) => <div key={k} className="flex justify-between"><dt className="text-muted">{k}</dt><dd className="font-medium">{v}</dd></div>)}</dl>}</Card>
        </div>
      </div>
      <Card title="Cameras" className="mt-4" pad={false}>
        <div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr className="border-b border-line"><Th>Name</Th><Th>Type</Th><Th>Location</Th><Th>Source</Th><Th>Active</Th><Th /></tr></thead><tbody>
          {cams.data?.map((c) => <tr key={c.id} className="border-b border-line last:border-0"><Td>{c.name}</Td><Td>{c.source_type}</Td><Td>{c.location}</Td><Td className="max-w-[16rem] truncate">{c.source_url ? c.source_url.replace(/\/\/[^@/]*@/, "//***@") : "-"}</Td><Td><StatusBadge status={c.is_active ? "verified" : "rejected"} /></Td>
            <Td>{isAdmin && c.is_active && c.source_type !== "upload" && <button className="text-xs font-semibold text-severe" onClick={async () => { await api.deactivateCamera(c.id); cams.reload(true); }}>Deactivate</button>}</Td></tr>)}</tbody></table></div>
        {isAdmin && <div className="grid gap-3 border-t border-line p-4 sm:grid-cols-5">
          <Label text="Name"><Input value={cam.name} onChange={(e) => setCam({ ...cam, name: e.target.value })} /></Label><Label text="Location"><Input value={cam.location} onChange={(e) => setCam({ ...cam, location: e.target.value })} /></Label>
          <Label text="Type"><Select value={cam.source_type} onChange={(e) => setCam({ ...cam, source_type: e.target.value as "cctv" | "webcam" })}><option value="cctv">CCTV / IP stream</option><option value="webcam">Webcam</option></Select></Label>
          <Label text="Webcam index or stream URL"><Input value={cam.source_url} onChange={(e) => setCam({ ...cam, source_url: e.target.value })} placeholder="rtsp://..." /></Label>
          <div className="flex items-end"><Button onClick={addCamera} disabled={cam.name.trim().length < 2}>Add camera</Button></div></div>}
      </Card>
      {isAdmin && users.data && <Card title="Users" className="mt-4" pad={false}><table className="w-full text-sm"><thead><tr className="border-b border-line"><Th>Username</Th><Th>E-mail</Th><Th>Role</Th></tr></thead><tbody>
        {users.data.map((u) => <tr key={u.id} className="border-b border-line last:border-0"><Td>{u.username}</Td><Td>{u.email}</Td><Td className="capitalize">{u.role}</Td></tr>)}</tbody></table></Card>}
    </>
  );
}

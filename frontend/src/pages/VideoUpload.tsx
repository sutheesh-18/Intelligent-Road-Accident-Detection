import { Play, Trash2, UploadCloud } from "lucide-react";
import { DragEvent, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Button, Card, Empty, ErrorBox, Input, Label, PageHeader, ProgressBar, Spinner, StatusBadge, Td, Th, cx, fmtBytes, fmtDate, fmtDur } from "../components/ui";
import { useAuth } from "../hooks/useAuth";
import { useAsync, usePolling } from "../hooks/useAsync";
import { api, mediaUrl } from "../services/api";
import type { RuntimeParams, Video } from "../services/types";

const MAX_MB = 500;
const OK_EXT = [".mp4", ".avi", ".mov"];

export default function VideoUpload() {
  const nav = useNavigate();
  const { isAdmin } = useAuth();
  const videos = useAsync(() => api.videos(), []);
  const settings = useAsync(() => api.runtime(), []);
  const [pct, setPct] = useState<number | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [drag, setDrag] = useState(false);
  const [preview, setPreview] = useState<Video | null>(null);
  const [opts, setOpts] = useState<Partial<RuntimeParams>>({});
  const [starting, setStarting] = useState<number | null>(null);
  const input = useRef<HTMLInputElement>(null);
  usePolling(() => videos.reload(true), 5000, !!videos.data?.items.some((v) => v.status === "processing"));

  async function upload(f?: File | null) {
    if (!f) return;
    setErr(null);
    const ext = f.name.slice(f.name.lastIndexOf(".")).toLowerCase();
    if (!OK_EXT.includes(ext)) return setErr(`Unsupported file type "${ext}". Use MP4, AVI or MOV.`);
    if (f.size > MAX_MB * 1024 * 1024) return setErr(`File is larger than ${MAX_MB} MB.`);
    setPct(0);
    try { const v = await api.uploadVideo(f, setPct); await videos.reload(true); setPreview(v); }
    catch (e) { setErr(e instanceof Error ? e.message : String(e)); } finally { setPct(null); if (input.current) input.current.value = ""; }
  }
  async function analyze(v: Video) {
    setStarting(v.id); setErr(null);
    try { const j = await api.startDetection(v.id, opts); nav(`/analysis?job=${j.id}`); }
    catch (e) { setErr(e instanceof Error ? e.message : String(e)); } finally { setStarting(null); }
  }
  const onDrop = (e: DragEvent) => { e.preventDefault(); setDrag(false); upload(e.dataTransfer.files?.[0]); };
  const s = settings.data;
  return (
    <>
      <PageHeader title="Video Upload" subtitle="Upload recorded traffic video (MP4, AVI, MOV - up to 500 MB), preview it, then run detection." />
      <div className="grid gap-4 xl:grid-cols-[1fr_380px]">
        <div className="space-y-4">
          <div onDragOver={(e) => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)} onDrop={onDrop}
            className={cx("rounded-panel border-2 border-dashed p-8 text-center transition", drag ? "border-brand bg-brand/10" : "border-line bg-panel")}>
            <UploadCloud className="mx-auto text-muted" size={34} />
            <p className="mt-2 font-semibold">Drag a video here, or</p>
            <input ref={input} type="file" accept=".mp4,.avi,.mov,video/mp4,video/quicktime,video/x-msvideo" className="sr-only" id="vid" onChange={(e) => upload(e.target.files?.[0])} />
            <Button className="mt-3" onClick={() => input.current?.click()} disabled={pct !== null}>Choose file</Button>
            {pct !== null && <div className="mx-auto mt-4 max-w-sm"><ProgressBar value={pct / 100} /><p className="mt-1 text-xs text-muted">Uploading {pct}%</p></div>}
          </div>
          {err && <ErrorBox message={err} />}
          <Card title="Uploaded videos" pad={false}>
            {videos.loading && !videos.data ? <Spinner /> : !videos.data?.items.length ? <Empty title="No videos yet">Uploaded videos appear here.</Empty> : (
              <div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr className="border-b border-line"><Th>File</Th><Th>Length</Th><Th>Size</Th><Th>Status</Th><Th>Uploaded</Th><Th /></tr></thead><tbody>
                {videos.data.items.map((v) => (
                  <tr key={v.id} className="border-b border-line last:border-0 hover:bg-raised">
                    <Td><button className="text-left font-semibold text-brand" onClick={() => setPreview(v)}>{v.original_name}</button><div className="text-xs text-muted">{v.width}x{v.height} @ {v.fps.toFixed(0)} fps</div></Td>
                    <Td>{fmtDur(v.duration_s)}</Td><Td>{fmtBytes(v.size_bytes)}</Td><Td><StatusBadge status={v.status} /></Td><Td>{fmtDate(v.created_at)}</Td>
                    <Td className="whitespace-nowrap text-right">
                      <Button variant="ghost" className="!py-1" loading={starting === v.id} disabled={v.status === "processing"} onClick={() => analyze(v)}><Play size={13} />Analyze</Button>
                      {isAdmin && <button aria-label={`Delete ${v.original_name}`} className="ml-1 rounded p-1.5 text-muted hover:text-severe" onClick={async () => { if (confirm("Delete this video?")) { try { await api.deleteVideo(v.id); if (preview?.id === v.id) setPreview(null); videos.reload(true); } catch (e) { setErr(String(e instanceof Error ? e.message : e)); } } }}><Trash2 size={15} /></button>}
                    </Td></tr>))}</tbody></table></div>)}
          </Card>
        </div>
        <div className="space-y-4">
          <Card title="Preview" pad={false}>
            {preview ? <div><video key={preview.id} src={mediaUrl(`/api/videos/${preview.id}/file`)} controls className="aspect-video w-full bg-black" />
              <div className="px-4 py-2 text-sm"><b>{preview.original_name}</b></div></div> : <Empty title="Select a video to preview" />}
          </Card>
          <Card title="Analysis options">
            <p className="mb-3 text-xs text-muted">Defaults come from Settings. Lower image size / higher frame step = faster on CPU.</p>
            <div className="grid grid-cols-2 gap-3">
              <Label text="Process every Nth frame"><Input type="number" min={1} max={30} placeholder={String(s?.frame_stride ?? 2)} onChange={(e) => setOpts({ ...opts, frame_stride: e.target.value ? Number(e.target.value) : undefined })} /></Label>
              <Label text="Detector image size"><Input type="number" min={160} max={1280} step={32} placeholder={String(s?.imgsz ?? 416)} onChange={(e) => setOpts({ ...opts, imgsz: e.target.value ? Number(e.target.value) : undefined })} /></Label>
              <Label text="Min. confidence"><Input type="number" min={0.05} max={0.95} step={0.05} placeholder={String(s?.conf ?? 0.35)} onChange={(e) => setOpts({ ...opts, conf: e.target.value ? Number(e.target.value) : undefined })} /></Label>
              <label className="mt-5 flex items-center gap-2 text-sm"><input type="checkbox" onChange={(e) => setOpts({ ...opts, save_annotated_video: e.target.checked || undefined })} />Save annotated video</label>
            </div>
          </Card>
        </div>
      </div>
    </>
  );
}

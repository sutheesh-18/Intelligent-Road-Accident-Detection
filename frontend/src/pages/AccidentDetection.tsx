import { Link } from "react-router-dom";
import { Card, Empty, ErrorBox, Notice, PageHeader, SeverityBadge, Spinner, StatusBadge, confText, fmtDate } from "../components/ui";
import { useAsync, usePolling } from "../hooks/useAsync";
import { api, mediaUrl } from "../services/api";

export default function AccidentDetection() {
  const ml = useAsync(() => api.mlStatus(), []);
  const acc = useAsync(() => api.accidents({ page_size: 12 }), []);
  usePolling(() => acc.reload(true), 8000);
  return (
    <>
      <PageHeader title="Accident Detection" subtitle="How incidents are detected, which engine is active, and the latest AI-flagged events." />
      <div className="grid gap-4 lg:grid-cols-3">
        <Card title="Active engine" className="lg:col-span-1">
          {ml.loading ? <Spinner /> : ml.error ? <ErrorBox message={ml.error} /> : ml.data && (
            <ul className="space-y-3 text-sm">
              <li><b>Vehicle detector:</b> {ml.data.vehicle_detector.weights} {ml.data.vehicle_detector.present ? "" : "(missing - will download)"}<div className="text-xs text-muted">{ml.data.vehicle_detector.note}</div></li>
              <li><b>Accident model:</b> {ml.data.accident_model.available ? "trained 1D-CNN + LSTM" : "none trained"}<div className="text-xs text-muted">{ml.data.accident_model.note}</div></li>
              <li><b>Severity model:</b> {ml.data.severity_model.available ? "trained XGBoost" : "none trained"}<div className="text-xs text-muted">{ml.data.severity_model.note}</div></li>
              <li className="text-xs text-muted">PyTorch {ml.data.torch} - {ml.data.cuda_available ? "GPU available" : "CPU inference"}</li>
            </ul>)}
        </Card>
        <Card title="How an accident is decided" className="lg:col-span-2">
          <ol className="list-decimal space-y-1.5 pl-5 text-sm">
            <li>YOLO finds vehicles; ByteTrack gives each a persistent ID and trajectory.</li>
            <li>Speed, deceleration, heading change and shape change are computed per vehicle, resolution-independently.</li>
            <li>A pair of vehicles is a <b>candidate</b> only if they come into contact <i>while moving relative to each other</i> and then show an abrupt speed loss or direction change. Overlapping boxes alone never count.</li>
            <li>The candidate must persist briefly, and - when a trained temporal model exists - be confirmed by it.</li>
            <li>Evidence (screenshot, clip, tracks) is saved and an alert is raised for <b>human verification</b>.</li>
          </ol>
          <div className="mt-3"><Notice tone="warn">Rule thresholds are uncalibrated defaults. Tune them on your camera's footage and measure precision / recall before relying on results.</Notice></div>
        </Card>
      </div>
      <h2 className="mb-3 mt-6 text-sm font-semibold uppercase tracking-wider text-muted">Latest flagged events</h2>
      {acc.loading && !acc.data ? <Spinner /> : !acc.data?.items.length ? <Card><Empty title="No accidents flagged yet" /></Card> : (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">{acc.data.items.map((a) => {
          const shot = a.evidence.find((e) => e.kind === "screenshot");
          return (
            <Link key={a.id} to={`/accidents/${a.id}`} className="overflow-hidden rounded-panel border border-line bg-panel hover:border-brand">
              <div className="aspect-video bg-black">{shot && <img loading="lazy" className="h-full w-full object-cover" alt={`Evidence for ${a.accident_uid}`} src={mediaUrl(`/api/evidence/${shot.id}/file`)} />}</div>
              <div className="space-y-1.5 p-3 text-sm">
                <div className="flex items-center justify-between"><b>{a.accident_uid}</b><StatusBadge status={a.status} /></div>
                <div className="flex items-center gap-2"><SeverityBadge severity={a.severity?.severity} /><span className="text-muted">confidence {confText(a.confidence)} ({a.confidence_source.replace("_", " ")})</span></div>
                <div className="text-xs text-muted">{fmtDate(a.detected_at)} - {a.camera_name} - engine: {a.detector}</div></div>
            </Link>);
        })}</div>)}
    </>
  );
}

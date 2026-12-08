export type Severity = "minor" | "moderate" | "severe";
export type AccidentStatus = "pending" | "verified" | "rejected";

export interface User { id: number; email: string; username: string; full_name: string; role: "admin" | "user"; is_active: boolean }
export interface Page<T> { items: T[]; total: number; page: number; page_size: number }
export interface Camera { id: number; name: string; location: string; source_type: string; source_url: string | null; is_active: boolean }
export interface Video { id: number; original_name: string; size_bytes: number; duration_s: number; fps: number; width: number; height: number; frame_count: number; status: string; camera_id: number | null; created_at: string }

export interface TrackSummary { id: number; cls: string; first_t: number; last_t: number; frames: number; mean_conf: number }
export interface JobSummary {
  processed_frames?: number; source_frames?: number; source_fps?: number; frame_stride?: number; processing_size?: number[];
  processing_fps?: number; latency_ms_mean?: number; latency_ms_p95?: number; elapsed_s?: number; unique_vehicles?: number;
  vehicles_by_class?: Record<string, number>; detections_by_class?: Record<string, number>; mean_track_confidence?: number;
  tracks?: TrackSummary[]; preview_frames?: string[]; accidents?: number; engine_mode?: string; accident_model_loaded?: boolean;
  severity_method?: string; annotated_video?: string | null;
}
export interface Job {
  id: number; video_id: number | null; camera_id: number | null; source_type: string; status: string; progress: number;
  processed_frames: number; total_frames: number; fps: number; avg_latency_ms: number; accidents_found: number; error: string | null;
  params: Record<string, unknown>; summary: JobSummary; created_at: string; started_at: string | null; finished_at: string | null;
  video_name: string | null; camera_name: string | null;
}
export interface Evidence { id: number; kind: "screenshot" | "clip" | "tracking"; file_name: string; mime_type: string; size_bytes: number }
export interface SeverityInfo { severity: Severity; method: "xgboost" | "heuristic"; confidence: number | null; probabilities: Record<string, number> | null; score: number; features: Record<string, number>; model_version: string; note: string }
export interface Accident {
  id: number; accident_uid: string; job_id: number | null; video_id: number | null; camera_id: number | null; camera_name: string | null; video_name: string | null;
  detected_at: string; event_time_s: number; frame_index: number; detector: string; confidence: number; confidence_source: string; rule_score: number;
  model_probability: number | null; involved_track_ids: number[]; involved_classes: string[]; status: AccidentStatus; verified_by: number | null;
  verified_at: string | null; verification_note: string | null; severity: SeverityInfo | null; evidence: Evidence[];
}
export interface Alert {
  id: number; alert_uid: string; accident_id: number; accident_uid: string; camera_id: number | null; camera_name: string | null; severity: Severity;
  confidence: number; confidence_source: string; status: AccidentStatus; message: string; created_at: string; event_time_s: number;
  screenshot_evidence_id: number | null; clip_evidence_id: number | null;
}
export interface DashboardStats {
  total_videos: number; videos_processed: number; total_accidents: number; severity: Record<Severity, number>;
  pending_verification: number; verified: number; rejected: number;
  trend: { date: string; minor: number; moderate: number; severe: number; total: number }[];
  recent_accidents: Accident[];
  detection: { jobs_completed: number; unique_vehicles: number; vehicles_by_class: Record<string, number>; avg_fps: number; avg_latency_ms: number };
}
export interface RuntimeParams {
  imgsz: number; conf: number; iou: number; frame_stride: number; max_width: number; accident_threshold: number; confirm_s: number;
  cooldown_s: number; clip_pre_s: number; clip_post_s: number; decision_mode: "auto" | "rules" | "hybrid" | "model"; device: "cpu" | "cuda" | "auto"; save_annotated_video: boolean;
}
export interface MlStatus {
  vehicle_detector: { weights: string; present: boolean; pretrained_only: boolean; note: string };
  accident_model: { available: boolean; meta: Record<string, unknown>; note: string };
  severity_model: { available: boolean; meta: Record<string, unknown>; note: string };
  metrics_available: Record<string, boolean>; torch: string; cuda_available: boolean;
}
export interface Health { status: string; database: string; app: string; environment: string; storage_free_gb: number | null; database_backend: string }

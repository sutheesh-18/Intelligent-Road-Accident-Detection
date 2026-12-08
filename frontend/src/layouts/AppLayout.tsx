import { Bell, Camera, Car, FileText, Gauge, History, LayoutDashboard, LogOut, Menu, Moon, ScanSearch, Settings as Cog, ShieldAlert, Sun, Upload, Video } from "lucide-react";
import { useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { cx } from "../components/ui";
import { useAuth } from "../hooks/useAuth";
import { useAsync, usePolling } from "../hooks/useAsync";
import { useTheme } from "../hooks/useTheme";
import { api } from "../services/api";

interface NavItem { to: string; label: string; icon: typeof Bell; end?: boolean; badge?: boolean }
const groups: { label: string; items: NavItem[] }[] = [
  { label: "Monitor", items: [{ to: "/", label: "Dashboard", icon: LayoutDashboard, end: true }, { to: "/live", label: "Live Monitoring", icon: Camera }] },
  { label: "Analyze", items: [
    { to: "/upload", label: "Video Upload", icon: Upload }, { to: "/analysis", label: "Video Analysis", icon: Video },
    { to: "/vehicles", label: "Vehicle Detection", icon: Car }, { to: "/detection", label: "Accident Detection", icon: ScanSearch },
    { to: "/severity", label: "Severity Analysis", icon: Gauge }] },
  { label: "Review", items: [{ to: "/history", label: "Accident History", icon: History }, { to: "/alerts", label: "Alerts", icon: Bell, badge: true }] },
  { label: "Manage", items: [{ to: "/reports", label: "Reports", icon: FileText }, { to: "/settings", label: "Settings", icon: Cog }] },
];

export default function AppLayout() {
  const { user, logout } = useAuth();
  const { dark, toggle } = useTheme();
  const nav = useNavigate();
  const [open, setOpen] = useState(false);
  const pending = useAsync(() => api.alerts({ status: "pending", page_size: 1 }), []);
  usePolling(() => pending.reload(true), 8000);
  const n = pending.data?.total ?? 0;

  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[250px_1fr]">
      <aside className={cx("fixed inset-y-0 left-0 z-30 w-[250px] overflow-y-auto border-r border-line bg-panel transition-transform lg:static lg:translate-x-0", open ? "translate-x-0" : "-translate-x-full")}>
        <div className="flex items-center gap-2.5 border-b border-line px-5 py-4">
          <span className="grid h-9 w-9 place-items-center rounded-panel bg-brand text-brand-ink"><ShieldAlert size={20} /></span>
          <div className="leading-tight"><div className="text-sm font-bold">Road Safety</div><div className="text-xs text-muted">Accident Detection</div></div>
        </div>
        <nav className="space-y-5 px-3 py-4" aria-label="Main">
          {groups.map((g) => (
            <div key={g.label}>
              <div className="mb-1.5 px-2 text-[11px] font-semibold uppercase tracking-widest text-muted">{g.label}</div>
              {g.items.map((it) => (
                <NavLink key={it.to} to={it.to} end={it.end} onClick={() => setOpen(false)}
                  className={({ isActive }) => cx("mb-0.5 flex items-center gap-3 rounded-panel px-3 py-2 text-sm font-medium", isActive ? "bg-brand/15 text-brand" : "text-ink/80 hover:bg-raised")}>
                  <it.icon size={17} /><span className="flex-1">{it.label}</span>
                  {it.badge && n > 0 && <span className="rounded-full bg-severe px-1.5 text-[11px] font-bold text-white">{n}</span>}
                </NavLink>
              ))}
            </div>
          ))}
        </nav>
      </aside>
      {open && <div className="fixed inset-0 z-20 bg-black/50 lg:hidden" onClick={() => setOpen(false)} />}
      <div className="min-w-0">
        <header className="sticky top-0 z-10 flex items-center justify-between border-b border-line bg-bg/90 px-4 py-2.5 backdrop-blur lg:px-8">
          <button className="rounded p-2 hover:bg-raised lg:hidden" onClick={() => setOpen(true)} aria-label="Open menu"><Menu size={20} /></button>
          <p className="hidden text-xs text-muted lg:block">AI detections are suggestions - a person must verify every incident.</p>
          <div className="flex items-center gap-2">
            <button onClick={toggle} className="rounded p-2 hover:bg-raised" aria-label="Toggle light/dark theme">{dark ? <Sun size={18} /> : <Moon size={18} />}</button>
            <div className="mx-1 hidden text-right leading-tight sm:block"><div className="text-sm font-semibold">{user?.full_name || user?.username}</div><div className="text-xs capitalize text-muted">{user?.role}</div></div>
            <button onClick={async () => { await logout(); nav("/login"); }} className="flex items-center gap-1.5 rounded-panel border border-line px-3 py-1.5 text-sm font-medium hover:bg-raised"><LogOut size={15} />Logout</button>
          </div>
        </header>
        <main className="mx-auto max-w-[1400px] px-4 py-6 lg:px-8"><Outlet /></main>
      </div>
    </div>
  );
}

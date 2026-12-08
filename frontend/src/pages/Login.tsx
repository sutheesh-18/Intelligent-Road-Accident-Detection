import { ShieldAlert } from "lucide-react";
import { FormEvent, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Button, Input, Label } from "../components/ui";
import { useAuth } from "../hooks/useAuth";

export default function Login() {
  const { login } = useAuth();
  const nav = useNavigate();
  const [u, setU] = useState(""); const [p, setP] = useState("");
  const [err, setErr] = useState<string | null>(null); const [busy, setBusy] = useState(false);
  async function submit(e: FormEvent) {
    e.preventDefault(); setBusy(true); setErr(null);
    try { await login(u.trim(), p); nav("/"); } catch (x) { setErr(x instanceof Error ? x.message : "Login failed"); } finally { setBusy(false); }
  }
  return (
    <div className="grid min-h-screen lg:grid-cols-[1.1fr_1fr]">
      <div className="relative hidden overflow-hidden bg-[#0b1a2e] p-12 text-white lg:flex lg:flex-col lg:justify-between">
        <svg className="absolute inset-0 h-full w-full opacity-[0.18]" aria-hidden="true">
          <defs><pattern id="lane" width="90" height="90" patternUnits="userSpaceOnUse"><path d="M45 0v40M45 56v34" stroke="#fff" strokeWidth="3" /></pattern></defs>
          <rect width="100%" height="100%" fill="url(#lane)" />
        </svg>
        <div className="relative flex items-center gap-3"><span className="grid h-10 w-10 place-items-center rounded-md bg-[#34bd80] text-[#06180f]"><ShieldAlert size={22} /></span><span className="font-bold">Road Safety Operations</span></div>
        <div className="relative max-w-md">
          <h1 className="text-4xl font-bold leading-tight">Spot incidents sooner. Verify them faster.</h1>
          <p className="mt-4 text-[#b9c6da]">Vehicle detection and tracking on live and recorded traffic video, with evidence clips saved for every suspected accident.</p>
        </div>
        <p className="relative text-xs text-[#8da0bd]">Severity shown is a visual estimate from motion cues, not a medical assessment.</p>
      </div>
      <div className="flex items-center justify-center p-6">
        <form onSubmit={submit} className="w-full max-w-sm space-y-4" aria-label="Sign in">
          <h2 className="text-2xl font-bold">Sign in</h2>
          <Label text="Username or e-mail"><Input value={u} onChange={(e) => setU(e.target.value)} autoComplete="username" required autoFocus /></Label>
          <Label text="Password"><Input type="password" value={p} onChange={(e) => setP(e.target.value)} autoComplete="current-password" required /></Label>
          {err && <p role="alert" className="rounded-panel border border-severe/40 bg-severe/10 px-3 py-2 text-sm text-severe">{err}</p>}
          <Button type="submit" loading={busy} className="w-full">Sign in</Button>
        </form>
      </div>
    </div>
  );
}

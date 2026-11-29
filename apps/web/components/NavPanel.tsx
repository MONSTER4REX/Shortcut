"use client";
import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { speak, stopSpeaking } from "@/lib/speech";
import { MetroLine, useApp } from "./shared";

export default function NavPanel({ session, onClose, onPosition }: { session: any; onClose: () => void; onPosition: (p: any, route: any, view: any) => void }) {
  const { lang, toast } = useApp();
  const [route, setRoute] = useState(session.route);
  const [view, setView] = useState(session.view);
  const [voice, setVoice] = useState(true);
  const [scenario, setScenario] = useState("normal");
  const [running, setRunning] = useState<"sim" | "gps" | null>(null);
  const stopRef = useRef<() => void>(() => {});
  const spoken = useRef("");

  useEffect(() => () => stopRef.current(), []);
  useEffect(() => {
    const ev = view.events || [];
    if (voice && ev.length) {
      const last = ev[ev.length - 1];
      const key = JSON.stringify(last) + view.progress_m;
      if (key !== spoken.current) {
        spoken.current = key;
        speak(last.text, lang);
      }
    }
  }, [view, voice, lang]);

  async function send(p: any) {
    const v = await api(`/navigation/${session.session_id}/location`, { body: { lat: p.lat, lng: p.lng, accuracy_m: p.accuracy_m, language: lang } });
    setView(v);
    onPosition({ lat: p.lat, lng: p.lng, accuracy: p.accuracy_m }, route, v);
    return v;
  }

  async function simulate() {
    stopRef.current();
    const sim = await api(`/navigation/${session.session_id}/simulated-trace?scenario=${scenario}`);
    let cancelled = false;
    stopRef.current = () => { cancelled = true; setRunning(null); };
    setRunning("sim");
    for (const p of sim.points) {
      if (cancelled) break;
      const v = await send(p);
      if (v.status === "arrived") break;
      await new Promise((r) => setTimeout(r, 700));
    }
    setRunning(null);
  }

  function realGps() {
    stopRef.current();
    const id = navigator.geolocation.watchPosition((pos) => send({ lat: pos.coords.latitude, lng: pos.coords.longitude, accuracy_m: pos.coords.accuracy }),
      (e) => toast(e.code === 1 ? "Location permission denied." : e.message, "err"), { enableHighAccuracy: true, maximumAge: 0 });
    stopRef.current = () => { navigator.geolocation.clearWatch(id); setRunning(null); };
    setRunning("gps");
  }

  async function reroute() {
    const r = await api(`/navigation/${session.session_id}/reroute`, { method: "POST" });
    if (!r.rerouted) return toast(r.reason, "err");
    setRoute(r.route); setView(r.view); onPosition(null, r.route, r.view);
    toast("New route from the nearest verified junction.");
  }

  async function finish(arrived: boolean) {
    stopRef.current(); stopSpeaking();
    await api(`/navigation/${session.session_id}/${arrived ? "complete" : "stop"}`, { body: arrived ? { arrived_confirmed: true } : {} });
    toast(arrived ? "Thanks! Arrival recorded." : "Navigation stopped.");
    onClose();
  }

  const banner: Record<string, [string, string]> = {
    gps_uncertain: ["bg-amber-100 text-amber-900", "GPS is weak. Instructions are paused."],
    possible_drift: ["bg-amber-100 text-amber-900", "Position jumped. Waiting for another fix before changing anything."],
    off_route: ["bg-red-100 text-red-900", "You have left the route."],
    arrived: ["bg-teal-100 text-teal-900", "You have arrived."],
  };
  const last = view.events?.[view.events.length - 1];
  return (
    <div className="card space-y-3 border-2 border-saffron-500 p-4">
      <div className="flex items-center justify-between">
        <div className="label">Navigating · {view.remaining_m} m left of {view.total_m} m</div>
        <label className="flex items-center gap-1 text-sm"><input type="checkbox" checked={voice} onChange={(e) => setVoice(e.target.checked)} /> Voice</label>
      </div>
      <div className="rounded-xl bg-saffron-600 p-4 text-xl font-bold leading-snug text-white" aria-live="polite">
        {view.instruction || (view.status === "arrived" ? "You have arrived." : last?.text || "Waiting for position…")}
      </div>
      {banner[view.status] && <div className={`rounded-lg px-3 py-2 text-sm font-semibold ${banner[view.status][0]}`}>{banner[view.status][1]}
        {view.status === "off_route" && <button className="ml-2 underline" onClick={reroute}>Find a way back</button>}</div>}
      <MetroLine current={view.next_checkpoint} done={view.completed} items={route.checkpoints.map((c: any) => ({
        sequence: c.sequence, title: c.landmark, action: c.action, community: c.via_community, muted: view.completed.includes(c.sequence),
      }))} />
      <div className="grid grid-cols-2 gap-2">
        <select className="input py-2" value={scenario} onChange={(e) => setScenario(e.target.value)} aria-label="Simulation scenario">
          <option value="normal">Simulated walk</option><option value="noisy">Simulated noisy GPS</option><option value="deviation">Simulated wrong turn</option>
        </select>
        {running ? <button className="btn-ghost" onClick={() => stopRef.current()}>■ Pause</button> : <button className="btn-teal" onClick={simulate}>▶ Play simulation</button>}
        <button className="btn-ghost" onClick={realGps} disabled={running === "gps"}>📍 Use real GPS</button>
        <button className="btn-ghost" onClick={() => speak(view.instruction || last?.text || "", lang)}>🔁 Repeat</button>
        {view.status === "arrived"
          ? <button className="btn-primary col-span-2" onClick={() => finish(true)}>✓ Confirm arrival</button>
          : <button className="btn-ghost col-span-2" onClick={() => finish(false)}>Stop navigation</button>}
      </div>
      <p className="text-xs text-stone-500">Simulation moves a labelled fake position along the planned line to test checkpoint logic. It is not live GPS.</p>
    </div>
  );
}

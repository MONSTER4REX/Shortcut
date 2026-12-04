"use client";
import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { speak } from "@/lib/speech";
import VoiceInput, { Provider } from "./VoiceInput";
import { ACTION_LABEL, MetroLine, MODE_LABEL, Section, StatusChip, useApp } from "./shared";

const DEMO_DIAGONAL = "Sabzi Mandi se seedha Gupta Dairy tak jao, wahan se tirchi wali nayi sadak pakdo, seedha Hanuman Mandir pahunch jaoge. Sab gaadiyan ja sakti hain.";
const FIXTURE_LABEL: Record<string, string> = { good: "galli walk", poor: "galli walk (poor quality)", galli: "galli walk", diagonal: "tirchi sadak walk", diagonal_poor: "tirchi sadak walk (poor quality)" };
const DEMO = "Mandir se seedha jao, Sharma medical store ke bagal wali gali se left lo, phir pehle chowk se right lekar market pahunch jaoge. Bike nikal sakti hai, lekin car nahi.";
const ACCESS_TEXT: Record<string, string> = { reported_allowed: "reported allowed", reported_not_allowed: "reported not allowed", unknown: "unknown" };

function readBack(ex: any) {
  const steps = ex.checkpoints.map((c: any) => `${ACTION_LABEL[c.action]?.label || c.action} ${c.action === "start" || c.action === "arrive" ? "at" : "at"} ${c.landmark || "an unnamed point"}`);
  const acc = Object.entries(ex.reported_accessibility).filter(([, v]) => v !== "unknown").map(([m, v]) => `${MODE_LABEL[m].label} ${ACCESS_TEXT[v as string]}`);
  return `I understood: ${steps.join(". ")}.${acc.length ? " " + acc.join(", ") + "." : ""} Is this correct?`;
}

export default function ContributeTab() {
  const { meta, inputLang, setOverlays, refreshNetwork, toast, user, goto } = useApp();
  const [speech, setSpeech] = useState<{ text: string; provider: Provider }>({ text: "", provider: "typed_text" });
  const [ex, setEx] = useState<any>(null);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [correction, setCorrection] = useState("");
  const [consent, setConsent] = useState({ process_audio: true, store_audio: false, publish_transcript: true });
  const [route, setRoute] = useState<any>(null);
  const [evidence, setEvidence] = useState<any>(null);
  const [mine, setMine] = useState<any[]>([]);
  const [gpsConsent, setGpsConsent] = useState(false);
  const [recording, setRecording] = useState<null | { id: number; pts: any[] }>(null);
  const recRef = useRef(recording);
  recRef.current = recording;

  const loadMine = () => api("/users/me/contributions").then(setMine).catch(() => {});
  useEffect(() => { loadMine(); setEx(null); setRoute(null); setEvidence(null); }, [user?.id]);
  useEffect(() => {
    if (route) setOverlays({ candidates: route.new_connections.map((c: any) => c.geometry), trace: route.trace_geometry,
      checkpoints: route.checkpoints.filter((c: any) => c.lat).map((c: any) => ({ lat: c.lat, lng: c.lng, sequence: c.sequence })) });
  }, [route]); // eslint-disable-line react-hooks/exhaustive-deps

  async function extract() {
    try {
      setRoute(null); setEvidence(null);
      setEx(await api("/ai/extract-route", { body: { text: speech.text, language: inputLang } }));
    } catch (e: any) { toast(e.message, "err"); }
  }
  async function answer(qid: string, value?: string) {
    const a = value ?? answers[qid];
    if (!a) return;
    try {
      const next = await api("/ai/clarify-route", { body: { extraction: ex, question_id: qid, answer: a } });
      setEx(next);
      next.clarification_errors?.length && toast(next.clarification_errors.at(-1), "err");
    } catch (e: any) { toast(e.message, "err"); }
  }
  async function applyCorrection() {
    const next = await api("/ai/correct-route", { body: { extraction: ex, correction } });
    const errs = next.clarification_errors?.slice(ex.clarification_errors?.length || 0) || [];
    if (errs.length) toast(errs.at(-1), "err"); else toast("Updated the affected step.");
    setEx(next); setCorrection("");
  }
  async function save() {
    try {
      let r = await api("/contributions", { body: { transcript: speech.text, extraction: ex, speech_provider: speech.provider, source_language: inputLang, consent } });
      r = await api(`/contributions/${r.id}/confirm`, { method: "POST" });
      setRoute(r); loadMine(); toast("Saved as a pending contribution. It is not routable yet.");
    } catch (e: any) { toast(e.message, "err"); }
  }
  async function attach(source: string, fixture = "good", trace?: any[]) {
    try {
      const r = await api(`/contributions/${route.id}/gps-evidence`, { body: { source, fixture, trace, consent: gpsConsent } });
      setEvidence(r.result); setRoute(r.route); refreshNetwork(); loadMine();
    } catch (e: any) { toast(e.message, "err"); }
  }
  function startGps() {
    if (!navigator.geolocation) return toast("Location is not available in this browser.", "err");
    const id = navigator.geolocation.watchPosition(
      (p) => setRecording((r) => r && { ...r, pts: [...r.pts, { lat: p.coords.latitude, lng: p.coords.longitude, accuracy_m: p.coords.accuracy, t: Date.now() / 1000 }] }),
      (e) => { toast(e.code === 1 ? "Location permission denied. You can still save a voice-only draft." : e.message, "err"); setRecording(null); },
      { enableHighAccuracy: true, maximumAge: 0 });
    setRecording({ id, pts: [] });
  }
  function stopGps() {
    const r = recRef.current;
    if (!r) return;
    navigator.geolocation.clearWatch(r.id);
    setRecording(null);
    attach("device_gps", "good", r.pts);
  }
  async function openMine(id: string) {
    const r = await api(`/contributions/${id}`);
    setRoute(r); setEx(r.extraction); setEvidence(null);
  }

  const blocking = ex?.clarification_questions?.filter((q: any) => q.blocking) || [];
  return (
    <div className="space-y-4">
      <Section title="Contribute a route">
        <VoiceInput providers={meta?.providers} language={inputLang} value={speech} onChange={setSpeech}
          prompt="Tell me about a local route or shortcut that existing maps do not show."
          placeholder="Describe the whole route from start to end, in any language." />
        <div className="mt-3 flex gap-2">
          <button className="btn-primary flex-1" disabled={!speech.text.trim()} onClick={extract}>Understand my route</button>
          <button className="btn-ghost" onClick={() => setSpeech({ text: DEMO, provider: "typed_text" })} title="Fills the simulated galli demo sentence">Demo: galli</button>
          <button className="btn-ghost" onClick={() => setSpeech({ text: DEMO_DIAGONAL, provider: "typed_text" })} title="Fills the simulated tirchi sadak demo sentence">Demo: tirchi sadak</button>
        </div>
      </Section>

      {ex && !route && (
        <Section title="Here is what I understood" right={<span className="chip bg-stone-100" title={ex.extractor_note}>{ex.extractor}</span>}>
          <MetroLine items={ex.checkpoints.map((c: any) => ({
            sequence: c.sequence, action: c.action, title: `${ACTION_LABEL[c.action]?.label}: ${c.landmark || "?"}`,
            subtitle: [c.road_type === "gali" ? "via gali / lane" : null, c.action === "pass" && ex.road_label ? `then ${ex.road_label} (new road)` : null, c.resolution_status.replace(/_/g, " ")].filter(Boolean).join(" · "),
          }))} />
          <div className="mb-3 flex flex-wrap gap-1.5">
            {Object.entries(ex.reported_accessibility).map(([m, v]: any) => (
              <span key={m} className={`chip ${v === "reported_allowed" ? "bg-teal-50 text-teal-800" : v === "reported_not_allowed" ? "bg-red-50 text-red-800" : "bg-stone-100 text-stone-500"}`}>
                {MODE_LABEL[m].icon} {MODE_LABEL[m].label}: {ACCESS_TEXT[v]}
              </span>
            ))}
          </div>
          <p className="mb-3 text-xs text-stone-500">Location: {ex.spatial_status}. Access claims stay “reported” until verified.</p>

          {ex.clarification_questions.map((q: any) => (
            <div key={q.id} className={`mb-3 rounded-xl p-3 ${q.blocking ? "bg-violet-50" : "bg-stone-50"}`}>
              <div className="font-semibold text-violet-950">{q.question}{!q.blocking && <span className="ml-1 text-xs font-normal text-stone-500">(optional)</span>}</div>
              {q.options?.length > 0 && (
                <div className="mt-2 flex flex-wrap gap-2">{q.options.map((o: string) => <button key={o} className="btn-ghost py-2 text-sm" onClick={() => answer(q.id, o)}>{o}</button>)}</div>
              )}
              <div className="mt-2 flex gap-2">
                <input className="input py-2" placeholder="Answer (speak with the mic above, or type)" value={answers[q.id] || ""}
                  onChange={(e) => setAnswers({ ...answers, [q.id]: e.target.value })} />
                <button className="btn-teal py-2" onClick={() => answer(q.id)}>OK</button>
              </div>
            </div>
          ))}

          <div className="mb-3 flex gap-2">
            <input className="input py-2" placeholder="Correction, e.g. “Left nahi, right lena hai”" value={correction} onChange={(e) => setCorrection(e.target.value)} />
            <button className="btn-ghost py-2" disabled={!correction} onClick={applyCorrection}>Fix</button>
          </div>
          <button className="btn-ghost mb-3 w-full" onClick={() => speak(readBack(ex), "en-IN")}>🔊 Read it back to me</button>

          <fieldset className="mb-3 space-y-1 text-sm">
            <legend className="label mb-1">Consent</legend>
            <label className="flex gap-2"><input type="checkbox" checked={consent.process_audio} onChange={(e) => setConsent({ ...consent, process_audio: e.target.checked })} /> Process my recording to create this contribution</label>
            <label className="flex gap-2"><input type="checkbox" checked={consent.publish_transcript} onChange={(e) => setConsent({ ...consent, publish_transcript: e.target.checked })} /> Show my description text to other users once verified</label>
            <label className="flex gap-2 text-stone-400"><input type="checkbox" disabled checked={false} readOnly /> Publish original audio (not available in this prototype; audio is never stored)</label>
          </fieldset>
          <button className="btn-primary w-full" disabled={blocking.length > 0} onClick={save}>
            {blocking.length ? `Answer ${blocking.length} question${blocking.length > 1 ? "s" : ""} first` : "✓ Yes, this is correct. Save it"}
          </button>
          <p className="mt-1 text-center text-xs text-stone-500">Confirming saves a pending contribution. It is not geographical verification.</p>
        </Section>
      )}

      {route && (
        <Section title={route.title} right={<StatusChip status={route.status} />}>
          <ol className="mb-3 space-y-1 text-sm">
            <Step ok label="Spoken description extracted and confirmed" done={route.contributor_confirmed} />
            <Step label="Spatial evidence accepted (GPS trace)" done={!!route.checks?.evidence_ok} />
            <Step label="New connection joins known junctions" done={!!route.checks?.junctions_ok} />
            <Step label="Description agrees with the trace" done={!!route.checks?.description_matches_trace} />
            <Step label="Two independent people verified it" done={route.status === "verified_active"} />
          </ol>
          {["awaiting_geographical_evidence", "draft"].includes(route.status) && route.is_mine && (
            <div className="space-y-2">
              <p className="text-sm text-stone-600">Voice gives the meaning; geometry needs evidence. A voice-only draft is saved but never routable.</p>
              <label className="flex gap-2 text-sm"><input type="checkbox" checked={gpsConsent} onChange={(e) => setGpsConsent(e.target.checked)} /> I consent to sharing this trace for verification (only the new connection is published).</label>
              <button className="btn-teal w-full" onClick={() => attach("simulated_fixture", "auto")}>Attach labelled SIMULATED walk trace (matches your description)</button>
              <button className="btn-ghost w-full" onClick={() => attach("simulated_fixture", "auto_poor")}>Try a SIMULATED poor-quality trace</button>
              {recording ? (
                <button className="btn w-full bg-red-600 text-white" onClick={stopGps}>■ Stop recording ({recording.pts.length} points)</button>
              ) : (
                <button className="btn-ghost w-full" onClick={startGps}>📍 Record my real GPS while walking (pedestrians only)</button>
              )}
              <p className="text-xs text-stone-500">Never record while driving or riding. Real traces only work inside the pilot area.</p>
            </div>
          )}
          {evidence && (
            <div className={`mt-3 rounded-xl p-3 text-sm ${evidence.quality.accepted && !evidence.problems.length && !evidence.mismatches.length ? "bg-teal-50 text-teal-900" : "bg-red-50 text-red-900"}`}>
              {evidence.fixture && <div className="mb-1 text-xs font-semibold uppercase tracking-wide opacity-70">Simulated fixture: {FIXTURE_LABEL[evidence.fixture] || evidence.fixture}</div>}
              <div className="font-semibold">GPS quality: {evidence.quality.accepted ? "accepted" : "rejected"} · {evidence.quality.points} points · median ±{evidence.quality.median_accuracy_m} m · max gap {evidence.quality.max_gap_m} m</div>
              {[...evidence.quality.reasons, ...evidence.problems, ...evidence.mismatches].map((r: string) => <div key={r}>• {r}</div>)}
              {evidence.connections.map((c: any) => <div key={c.from_node}>• New off-network connection found: {c.distance_m} m between {c.from_node} and {c.to_node} (kept as recorded, not snapped).</div>)}
            </div>
          )}
          {route.status === "pending_community_verification" && (
            <p className="mt-3 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">
              Candidate connection shown in amber on the map. It does not route yet. Switch user to <b>Arjun</b> and <b>Simran</b> and open <button className="underline" onClick={() => goto("verify")}>Verify</button>.
            </p>
          )}
          {route.checkpoints.length > 0 && (
            <div className="mt-3">
              <div className="label mb-2">Checkpoints placed from evidence</div>
              <MetroLine items={route.checkpoints.map((c: any) => ({ sequence: c.sequence, action: c.maneuver_type, title: c.name, subtitle: c.geographical_confidence.replace(/_/g, " ") }))} />
            </div>
          )}
        </Section>
      )}

      <Section title="My contributions">
        {mine.length === 0 ? <p className="text-sm text-stone-500">Nothing yet for this user.</p> : (
          <ul className="divide-y divide-stone-100">{mine.map((m) => (
            <li key={m.id} className="flex items-center justify-between gap-2 py-2">
              <button className="text-left text-sm font-semibold underline-offset-2 hover:underline" onClick={() => openMine(m.id)}>{m.title} <span className="font-normal text-stone-400">v{m.version}</span></button>
              <StatusChip status={m.status} />
            </li>))}</ul>
        )}
      </Section>
    </div>
  );
}

function Step({ label, done }: { label: string; done: boolean; ok?: boolean }) {
  return <li className={done ? "text-teal-800" : "text-stone-500"}>{done ? "✓" : "○"} {label}</li>;
}

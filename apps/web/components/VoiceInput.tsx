"use client";
import { useRef, useState } from "react";
import { api } from "@/lib/api";
import { WavRecorder } from "@/lib/audio";
import { browserListen, browserSttAvailable } from "@/lib/speech";

export type Provider = "sarvam" | "wispr_flow" | "browser_web_speech" | "typed_text";

export default function VoiceInput({
  providers, language, value, onChange, placeholder, prompt, compact,
}: {
  providers: any;
  language: string;
  value: { text: string; provider: Provider };
  onChange: (v: { text: string; provider: Provider }) => void;
  placeholder?: string;
  prompt?: string;
  compact?: boolean;
}) {
  const ready = (p: Provider) => !!providers?.[p]?.configured;
  const defaultProvider: Provider = ready("sarvam") ? "sarvam" : ready("wispr_flow") ? "wispr_flow"
    : browserSttAvailable() ? "browser_web_speech" : "typed_text";
  const [provider, setProvider] = useState<Provider>(defaultProvider);
  const [state, setState] = useState<"idle" | "recording" | "processing">("idle");
  const [error, setError] = useState<string | null>(null);
  const rec = useRef<WavRecorder | null>(null);
  const listener = useRef<{ stop: () => void; done: Promise<string> } | null>(null);

  async function start() {
    setError(null);
    try {
      if (provider === "browser_web_speech") {
        if (!browserSttAvailable()) throw new Error("This browser has no built-in speech recognition. Try Chrome, or type instead.");
        const l = browserListen(language, (t) => onChange({ text: t, provider: "browser_web_speech" }));
        listener.current = l;
        setState("recording");
        l.done.then((t) => { if (t) onChange({ text: t, provider: "browser_web_speech" }); setState("idle"); })
          .catch((e) => { setError(e.message); setState("idle"); });
      } else if (provider === "wispr_flow" || provider === "sarvam") {
        rec.current = new WavRecorder();
        await rec.current.start();
        setState("recording");
      }
    } catch (e: any) {
      setError(e?.name === "NotAllowedError" ? "Microphone permission was denied. You can still type the route below." : e.message);
      setState("idle");
    }
  }

  async function stop() {
    if (provider === "browser_web_speech") {
      listener.current?.stop();
      return;
    }
    if (!rec.current) return;
    setState("processing");
    try {
      const wav = await rec.current.stop();
      const form = new FormData();
      form.append("file", wav, "speech.wav");
      form.append("language", language);
      form.append("provider", provider);
      const res = await api("/speech/transcribe", { form });
      onChange({ text: res.text, provider: res.provider });
      if (res.fallback_used) setError(`First provider failed, used disclosed fallback ${res.provider.replace(/_/g, " ")}.`);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setState("idle");
    }
  }

  const options: { id: Provider; label: string; ok: boolean; note: string }[] = [
    { id: "sarvam", label: "Sarvam", ok: ready("sarvam"), note: providers?.sarvam?.message || "" },
    { id: "wispr_flow", label: "Wispr Flow", ok: ready("wispr_flow"), note: providers?.wispr_flow?.message || "" },
    { id: "browser_web_speech", label: "Browser speech", ok: browserSttAvailable(), note: "Built-in browser recognition" },
    { id: "typed_text", label: "Type", ok: true, note: "Text fallback" },
  ];

  return (
    <div className="space-y-3">
      {prompt && <p className="text-lg font-semibold leading-snug text-stone-800">{prompt}</p>}
      <div className="flex flex-wrap gap-1.5" role="radiogroup" aria-label="Speech provider">
        {options.map((o) => (
          <button key={o.id} type="button" role="radio" aria-checked={provider === o.id}
            onClick={() => setProvider(o.id)} title={o.note}
            className={`chip border ${provider === o.id ? "border-saffron-600 bg-saffron-50 text-saffron-700" : "border-stone-200 bg-white text-stone-600"}`}>
            {o.label}{!o.ok && o.id === "sarvam" ? " · key not set" : ""}{!o.ok && o.id === "wispr_flow" ? " · partners only" : ""}
            {!o.ok && o.id === "browser_web_speech" ? " · not in this browser" : ""}
          </button>
        ))}
      </div>
      {(provider === "wispr_flow" || provider === "sarvam") && !options.find((o) => o.id === provider)?.ok && (
        <p className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">
          {provider === "wispr_flow"
            ? <>Wispr Flow&apos;s API is not publicly available (partners only), so it is off. Use Sarvam, browser speech or typing.</>
            : <>SARVAM_API_KEY not set: add it to <code>.env</code> to transcribe on the server. Browser speech or typing works without a key.</>}
        </p>
      )}
      {provider !== "typed_text" && (
        <div className="flex items-center gap-4">
          <button type="button" aria-label={state === "recording" ? "Stop recording" : "Start recording"}
            disabled={state === "processing" || ((provider === "wispr_flow" || provider === "sarvam") && !ready(provider))}
            onClick={state === "recording" ? stop : start}
            className={`flex ${compact ? "h-16 w-16" : "h-24 w-24"} shrink-0 items-center justify-center rounded-full text-white shadow-lg transition disabled:opacity-40 ${state === "recording" ? "animate-pulse bg-red-600" : "bg-saffron-600 hover:bg-saffron-700"}`}>
            {state === "recording" ? (
              <span className="h-7 w-7 rounded-md bg-white" />
            ) : (
              <svg viewBox="0 0 24 24" className="h-10 w-10" fill="currentColor" aria-hidden><path d="M12 15a3 3 0 0 0 3-3V6a3 3 0 1 0-6 0v6a3 3 0 0 0 3 3Zm5-3a5 5 0 0 1-10 0H5a7 7 0 0 0 6 6.92V21h2v-2.08A7 7 0 0 0 19 12h-2Z" /></svg>
            )}
          </button>
          <div className="text-sm text-stone-600">
            {state === "recording" ? "Listening… tap to stop." : state === "processing" ? "Transcribing…" : "Tap the mic and speak naturally. Mixed languages are fine."}
            <div className="mt-1 text-xs text-stone-400">Audio is sent only for transcription and is not stored.</div>
          </div>
        </div>
      )}
      {error && <p className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-800" role="alert">{error}</p>}
      <div>
        <label className="label">Transcript (editable)</label>
        <textarea className="input mt-1 min-h-[96px]" value={value.text} placeholder={placeholder}
          onChange={(e) => onChange({ text: e.target.value, provider: value.provider === "typed_text" || !value.text ? "typed_text" : value.provider })} />
        {value.text && <div className="mt-1 text-xs text-stone-500">Provider: <b>{value.provider.replace(/_/g, " ")}</b>{value.provider !== "typed_text" ? " (edited text keeps the original provider label)" : ""}</div>}
      </div>
    </div>
  );
}

/** Browser speech services. Both are disclosed to the user as the provider when used. */
export const SPEECH_LANG: Record<string, string> = { hi: "hi-IN", en: "en-IN", pa: "pa-IN", hinglish: "hi-IN" };

export function browserSttAvailable() {
  if (typeof window === "undefined") return false;
  return Boolean((window as any).SpeechRecognition || (window as any).webkitSpeechRecognition);
}

export function browserListen(lang: string, onPartial: (t: string) => void): { stop: () => void; done: Promise<string> } {
  const SR = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
  const r = new SR();
  r.lang = SPEECH_LANG[lang] || "hi-IN";
  r.continuous = true;
  r.interimResults = true;
  let finalText = "";
  const done = new Promise<string>((resolve, reject) => {
    r.onresult = (e: any) => {
      let interim = "";
      finalText = "";
      for (let i = 0; i < e.results.length; i++) {
        const t = e.results[i][0].transcript;
        if (e.results[i].isFinal) finalText += t + " ";
        else interim += t;
      }
      onPartial((finalText + interim).trim());
    };
    r.onerror = (e: any) => reject(new Error(e.error === "not-allowed" ? "Microphone permission denied" : `Speech error: ${e.error}`));
    r.onend = () => resolve(finalText.trim());
  });
  r.start();
  return { stop: () => r.stop(), done };
}

export function speak(text: string, lang: string, rate = 1): { ok: boolean; voice?: string } {
  if (typeof window === "undefined" || !window.speechSynthesis) return { ok: false };
  window.speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  const code = SPEECH_LANG[lang] || lang;
  u.lang = code;
  u.rate = rate;
  const voice = window.speechSynthesis.getVoices().find((v) => v.lang.replace("_", "-").startsWith(code.slice(0, 2)));
  if (voice) u.voice = voice;
  window.speechSynthesis.speak(u);
  return { ok: true, voice: voice?.name };
}

export function stopSpeaking() {
  if (typeof window !== "undefined") window.speechSynthesis?.cancel();
}

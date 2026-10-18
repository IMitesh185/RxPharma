import { useCallback, useEffect, useRef, useState } from "react";

export type VoiceLang = "hi-IN" | "mr-IN" | "en-IN";
export const VOICE_LANGS: { id: VoiceLang; label: string }[] = [
  { id: "hi-IN", label: "Hindi" },
  { id: "mr-IN", label: "Marathi" },
  { id: "en-IN", label: "English" },
];

const LANG_KEY = "rx.voice.lang.v1";

type Recognition = {
  lang: string; continuous: boolean; interimResults: boolean; maxAlternatives: number;
  onresult: ((event: { results: ArrayLike<ArrayLike<{ transcript: string }> & { isFinal: boolean }> }) => void) | null;
  onerror: ((event: { error: string }) => void) | null;
  onend: (() => void) | null;
  start(): void; stop(): void; abort(): void;
};

function engine(): (new () => Recognition) | null {
  const w = window as unknown as { SpeechRecognition?: new () => Recognition; webkitSpeechRecognition?: new () => Recognition };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
}

const MESSAGES: Record<string, string> = {
  "not-allowed": "The microphone is blocked. Allow it for this app.",
  "service-not-allowed": "Speech recognition is not available on this PC.",
  "audio-capture": "No microphone was found.",
  network: "Speech recognition needs a connection here. Type the request instead.",
  "no-speech": "Nothing was heard.",
};

/** Push-to-talk speech input. The recogniser is whatever the browser engine offers; when it
 *  offers none (or cannot work offline) `supported` is false and the typed line still works. */
export function useSpeech(onFinal: (text: string) => void) {
  const [lang, setLangState] = useState<VoiceLang>(() => {
    const saved = localStorage.getItem(LANG_KEY);
    return (VOICE_LANGS.some((l) => l.id === saved) ? saved : "hi-IN") as VoiceLang;
  });
  const [listening, setListening] = useState(false);
  const [interim, setInterim] = useState("");
  const [error, setError] = useState("");
  const active = useRef<Recognition | null>(null);
  const finalHandler = useRef(onFinal);
  finalHandler.current = onFinal;
  const supported = engine() !== null;

  const setLang = useCallback((next: VoiceLang) => {
    setLangState(next);
    try { localStorage.setItem(LANG_KEY, next); } catch { /* the choice is kept for this session */ }
  }, []);

  const stop = useCallback(() => { active.current?.stop(); }, []);

  const start = useCallback(() => {
    const Engine = engine();
    if (!Engine || active.current) return;
    const rec = new Engine();
    rec.lang = lang;
    rec.continuous = false;
    rec.interimResults = true;
    rec.maxAlternatives = 1;
    let heard = "";
    rec.onresult = (event) => {
      let text = "";
      let done = false;
      for (let i = 0; i < event.results.length; i++) {
        text += event.results[i][0].transcript;
        done = event.results[i].isFinal;
      }
      heard = text.trim();
      if (done) setInterim(""); else setInterim(heard);
    };
    rec.onerror = (event) => { setError(MESSAGES[event.error] ?? `Speech recognition failed (${event.error}).`); };
    rec.onend = () => {
      active.current = null;
      setListening(false);
      setInterim("");
      if (heard) finalHandler.current(heard);
    };
    setError("");
    active.current = rec;
    setListening(true);
    try { rec.start(); } catch { active.current = null; setListening(false); }
  }, [lang]);

  useEffect(() => () => { active.current?.abort(); }, []);

  return { supported, listening, interim, error, lang, setLang, start, stop };
}

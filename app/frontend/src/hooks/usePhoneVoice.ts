import { useEffect, useRef } from "react";
import { subscribeChanges, takePhoneWords, type PhoneWords } from "../ipc";

/** Words a paired phone heard. Each is handed over once, as soon as the phone sends it (and once on mount, for words
 *  sent while this screen was elsewhere; the shop PC drops anything older than two minutes). It is only ever words to
 *  confirm: nothing is added because a phone said so. */
export function usePhoneVoice(onWords: (words: PhoneWords) => void, enabled: boolean): void {
  const latest = useRef(onWords);
  latest.current = onWords;
  useEffect(() => {
    if (!enabled) return;
    let alive = true;
    let taking = false;
    const take = async () => {
      if (taking) return;
      taking = true;
      try {
        const words = await takePhoneWords();
        if (alive && words) latest.current(words);
      } catch { /* the shop PC is busy or restarting: the next notice tries again */ } finally { taking = false; }
    };
    void take();
    const stop = subscribeChanges(["voice:main"], () => void take(), () => void take());
    return () => { alive = false; stop(); };
  }, [enabled]);
}

#!/usr/bin/env python3
import json, os, subprocess, sys
import numpy as np

def decode(audio):
    p = subprocess.run(['ffmpeg', '-v', 'error', '-i', audio, '-f', 'f32le', '-ac', '1',
                        '-ar', '16000', '-'], capture_output=True, check=True)
    return np.frombuffer(p.stdout, dtype='<f4').copy()

def main():
    audio, out = sys.argv[1], sys.argv[2]
    model = sys.argv[3] if len(sys.argv) > 3 else 'base'
    from faster_whisper import WhisperModel
    m = WhisperModel(model, device='cpu', compute_type='int8', cpu_threads=os.cpu_count())
    segs, info = m.transcribe(decode(audio), word_timestamps=True, vad_filter=False,
                              condition_on_previous_text=False, beam_size=5, language='en')
    words = []
    for s in segs:
        for w in (s.words or []):
            words.append({'raw': w.word.strip(), 't': round(float(w.start), 2), 'e': round(float(w.end), 2)})
        print('seg %.1f-%.1f (%d words)' % (s.start, s.end, len(s.words or [])), flush=True)
    json.dump({'model': model, 'words': words}, open(out, 'w'))
    print('ASR_DONE words=%d' % len(words))

main()
 
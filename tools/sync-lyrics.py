#!/usr/bin/env python3
import json, os, re, subprocess, sys, tempfile, unicodedata
from difflib import SequenceMatcher

CHROME = re.compile(r'^(you might also like|sign up|embed|see .* live|get tickets|lyrics|about|q&a|comments|\d+ (?:viewers?|contributors?)|\d+ embed)\s*$', re.I)
SECTION = re.compile(r'^\[[^\]]*\]$')
MDLINK = re.compile(r'\[([^\]]*)\]\((?:[^)]*)\)')
DATELINE = re.compile(r'^[A-Z][a-z]{2}\.? \d{1,2}, \d{4}$')

def delink(line):
    out = MDLINK.sub(lambda m: m.group(1), line)
    return re.sub(r'\s+', ' ', out).strip()

TITLE_MARKER = re.compile(r'^.{1,60} Lyrics$')
RELATED = re.compile(r'^you might also like\s*$', re.I)

def clean(raw):
    raw_lines = [delink(ln) for ln in raw.splitlines()]

    start = 0
    for i, ln in enumerate(raw_lines):
        if TITLE_MARKER.match(ln):
            start = i + 1
            break

    lines, skipping_related = [], False
    for ln in raw_lines[start:]:
        if not ln:
            skipping_related = False
            continue
        if RELATED.match(ln):
            skipping_related = True
            continue
        if skipping_related:
            if SECTION.match(ln):
                skipping_related = False
            else:
                continue
        if CHROME.match(ln): continue
        if SECTION.match(ln): continue
        if DATELINE.match(ln): continue
        if re.match(r'^https?://', ln): continue
        lines.append(ln)
    return lines

HOMOGLYPHS = str.maketrans({
    'а': 'a', 'А': 'A', 'е': 'e', 'Е': 'E',
    'о': 'o', 'О': 'O', 'р': 'p', 'Р': 'P',
    'с': 'c', 'С': 'C', 'у': 'y', 'У': 'Y',
    'х': 'x', 'Х': 'X', 'і': 'i', 'І': 'I',
    'ο': 'o', 'Α': 'A', 'Β': 'B', 'Ε': 'E',
})

def norm_word(w):
    w = w.translate(HOMOGLYPHS)
    w = unicodedata.normalize('NFKD', w)
    w = ''.join(c for c in w if not unicodedata.combining(c))
    w = w.lower().replace('’', "'").replace('‘', "'")
    w = re.sub(r"[^a-z0-9']", '', w)
    w = re.sub(r"^'+|'+$", '', w)
    return w

VARIANTS = {'gonna': 'going', 'wanna': 'want', 'cause': 'because', 'cuz': 'because',
            'tryna': 'trying', 'yeah': 'yea', 'woah': 'whoa', 'oooh': 'ooh', 'ohh': 'oh',
            'im': 'i', 'aint': 'not', 'til': 'until'}

def canon(w):
    w = norm_word(w)
    return VARIANTS.get(w, w)

def decode(audio):
    import numpy as np
    p = subprocess.run(['ffmpeg', '-v', 'error', '-i', audio, '-f', 'f32le', '-ac', '1',
                        '-ar', '16000', '-'], capture_output=True, check=True)
    return np.frombuffer(p.stdout, dtype='<f4').copy()

def transcribe(audio_arr, model_size):
    from faster_whisper import WhisperModel
    m = WhisperModel(model_size, device='cpu', compute_type='int8', cpu_threads=os.cpu_count())
    segs, _ = m.transcribe(audio_arr, word_timestamps=True, vad_filter=False,
                           condition_on_previous_text=False, beam_size=5)
    words = []
    for s in segs:
        for w in (s.words or []):
            c = canon(w.word)
            if c: words.append({'w': c, 'raw': w.word.strip(), 't': float(w.start), 'e': float(w.end)})
    return words

def line_tokens(lines):
    toks, owner = [], []
    for i, ln in enumerate(lines):
        for w in ln.split():
            c = canon(w)
            if c:
                toks.append(c); owner.append(i)
    return toks, owner

def anchor(lines, asr):
    hyp = [w['w'] for w in asr]

    owner = []
    word_lines = []
    for li, ln in enumerate(lines):
        for w in ln.split():
            c = canon(w)
            if c:
                word_lines.append(c)
                owner.append(li)

    word_time = [None] * len(word_lines)
    sm = SequenceMatcher(None, word_lines, hyp, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal':
            for k in range(i2 - i1):
                word_time[i1 + k] = asr[j1 + k]['t']
        elif tag == 'replace':
            la, lb = i2 - i1, j2 - j1
            if lb == 0:
                continue
            if lb > la * 3 + 2 or la > lb * 3 + 2:
                continue
            span = asr[j2 - 1]['t'] - asr[j1]['t']
            if la > 0 and span / la > 0.9:
                continue
            for k in range(la):
                idx = j1 + min(lb - 1, (k * lb) // max(la, 1))
                word_time[i1 + k] = asr[idx]['t']

    first, hits = {}, {}
    nref = len(word_lines)
    nmatch = sum(1 for t in word_time if t is not None)
    for i, t in enumerate(word_time):
        if t is None:
            continue
        li = owner[i]
        if li not in first or t < first[li]:
            first[li] = t
        hits[li] = hits.get(li, 0) + 1
    return first, hits, nref, nmatch

DEFAULT_PACE = 0.3

def fill(lines, first, total_dur):
    n = len(lines)
    known = sorted(first)
    if not known: raise SystemExit('no lines matched the audio at all')
    ts = [None] * n
    for i in known: ts[i] = first[i]
    weight = [max(len(lines[i].split()), 1) for i in range(n)]

    time_sum = word_sum = 0.0
    for a, b in zip(known, known[1:]):
        time_sum += ts[b] - ts[a]
        word_sum += sum(weight[j] for j in range(a, b))
    pace = (time_sum / word_sum) if word_sum > 0 else DEFAULT_PACE
    pace = max(0.12, min(pace, 0.8))

    lead, tail = known[0], known[-1]
    for i in range(lead - 1, -1, -1):
        ts[i] = max(0.0, ts[i + 1] - pace * weight[i])
    for a, b in zip(known, known[1:]):
        gap = [j for j in range(a + 1, b)]
        if not gap: continue
        span = ts[b] - ts[a]
        wsum = sum(weight[j] for j in gap) + weight[a]
        acc = weight[a]
        for j in gap:
            ts[j] = ts[a] + span * (acc / wsum)
            acc += weight[j]
    for i in range(tail + 1, n):
        ts[i] = ts[i - 1] + max(0.6, pace * weight[i])
    for i in range(1, n):
        if ts[i] <= ts[i - 1]: ts[i] = ts[i - 1] + 0.25
    if total_dur:
        cap = max(total_dur - 0.3, 0)
        for i in range(n - 1, -1, -1):
            if ts[i] <= cap:
                break
            ts[i] = cap
            cap = max(cap - 0.2, 0)
    return ts

def stamp(t):
    if t < 0: t = 0
    m = int(t // 60); s = t - m * 60
    return '[%02d:%05.2f]' % (m, s)

def duration(audio):
    try:
        out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                              '-of', 'csv=p=0', audio], capture_output=True, text=True, check=True)
        return float(out.stdout.strip())
    except Exception:
        return 0.0

def main():
    if len(sys.argv) < 4:
        print('usage: sync-lyrics.py <audio> <lyrics.txt> <key> [model]'); sys.exit(2)
    audio, txt, key = sys.argv[1], sys.argv[2], sys.argv[3]
    model_size = sys.argv[4] if len(sys.argv) > 4 else 'small'
    raw = open(txt, encoding='utf-8').read()
    lines = clean(raw)
    if not lines: raise SystemExit('no lyric lines found in ' + txt)
    dur = duration(audio)
    asr = transcribe(decode(audio), model_size)
    first, hits, nref, nmatch = anchor(lines, asr)
    ts = fill(lines, first, dur)
    synced = '\n'.join(stamp(t) + ' ' + ln for t, ln in zip(ts, lines))
    out = {'synced': synced, 'plain': '\n'.join(lines)}
    os.makedirs('data/lyrics', exist_ok=True)
    path = 'data/lyrics/%s.json' % key
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False)
    idx = []
    if os.path.exists('data/lyrics-index.json'):
        idx = json.load(open('data/lyrics-index.json'))
    if key not in idx:
        idx.append(key)
        with open('data/lyrics-index.json', 'w', encoding='utf-8') as f:
            json.dump(sorted(idx), f)
    cov = len(first) / len(lines)
    print('lines: %d   anchored: %d (%.0f%%)' % (len(lines), len(first), cov * 100))
    print('asr words: %d   ref words: %d   matched: %d (%.0f%%)' % (len(asr), nref, nmatch, 100.0 * nmatch / max(nref, 1)))
    print('span: %s -> %s   audio: %.1fs' % (stamp(ts[0]), stamp(ts[-1]), dur))
    print('wrote ' + path)
    weak = [i for i in range(len(lines)) if i not in first]
    if weak:
        print('interpolated (no ASR anchor): lines ' + ', '.join(str(i + 1) for i in weak[:40]))
    if os.environ.get('NO_UPLOAD') != '1':
        subprocess.run(['bash', '-c', '. ~/.bashrc >/dev/null 2>&1; node tools/upload-lyrics.mjs "$0"', key], check=False)

main()
 
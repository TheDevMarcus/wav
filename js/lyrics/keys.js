const base = (s) => String(s || '')
  .replace(/[\[(][^\])]*[\])]/g, ' ')
  .replace(/\s+v\d+\s*$/i, ' ')
  .replace(/\*/g, '')
  .toLowerCase().normalize('NFKD').replace(/[̀-ͯ]/g, '')
  .replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');

const ver = (s) => ((String(s || '').match(/\[\s*(v\d+)\s*\]|\bv(\d+)\s*$/i) || []).slice(1).find(Boolean) || '').toLowerCase().replace(/^(\d)/, 'v$1');

export function titleKeys(name) {
  const b = base(name);
  if (!b) return [];
  const v = ver(name);
  return v ? ['t-' + b + '-' + v, 't-' + b] : ['t-' + b];
}

export function lyricKeys(t) {
  const out = [];
  if (t.id != null && t.id !== '') out.push((t.artistKey ? t.artistKey + '-' : '') + t.id);
  titleKeys(t.name || t.title).forEach((k) => { if (!out.includes(k)) out.push(k); });
  return out;
}
 
import crypto from 'node:crypto';

const BUCKET = 'kikbio';
export const PUBLIC = 'https://YOUR-R2-PUBLIC-BUCKET.r2.dev';

const sha = (d) => crypto.createHash('sha256').update(d).digest('hex');
const hmac = (k, d) => crypto.createHmac('sha256', k).update(d).digest();

function creds() {
  const id = process.env.CLOUDFLARE_R2_ACCESS_KEY, secret = process.env.CLOUDFLARE_R2_SECRET_KEY, endpoint = process.env.CLOUDFLARE_R2_ENDPOINT;
  if (!id || !secret || !endpoint) throw new Error('R2 env vars missing (source ~/.bashrc)');
  return { id, secret, endpoint: endpoint.replace(/\/$/, '') };
}

async function signed(method, key, body, extra) {
  const { id, secret, endpoint } = creds();
  const url = new URL(endpoint + '/' + BUCKET + '/' + key.split('/').map(encodeURIComponent).join('/'));
  const now = new Date().toISOString().replace(/[:-]|\.\d{3}/g, '');
  const day = now.slice(0, 8);
  const hash = sha(body || '');
  const headers = { host: url.host, 'x-amz-content-sha256': hash, 'x-amz-date': now, ...extra };
  const names = Object.keys(headers).map((h) => h.toLowerCase()).sort();
  const lower = Object.fromEntries(Object.entries(headers).map(([k, v]) => [k.toLowerCase(), String(v).trim()]));
  const canon = [method, url.pathname, '', names.map((h) => h + ':' + lower[h]).join('\n') + '\n', names.join(';'), hash].join('\n');
  const scope = day + '/auto/s3/aws4_request';
  const toSign = ['AWS4-HMAC-SHA256', now, scope, sha(canon)].join('\n');
  const k = hmac(hmac(hmac(hmac('AWS4' + secret, day), 'auto'), 's3'), 'aws4_request');
  const sig = crypto.createHmac('sha256', k).update(toSign).digest('hex');
  delete headers.host;
  headers.authorization = `AWS4-HMAC-SHA256 Credential=${id}/${scope}, SignedHeaders=${names.join(';')}, Signature=${sig}`;
  const r = await fetch(url, { method, headers, body: body || undefined });
  if (!r.ok) throw new Error(method + ' ' + key + ' -> HTTP ' + r.status + ' ' + (await r.text()).slice(0, 200));
  return r;
}

export function r2Put(key, body, contentType, cacheControl) {
  const extra = { 'content-type': contentType };
  if (cacheControl) extra['cache-control'] = cacheControl;
  return signed('PUT', key, Buffer.isBuffer(body) ? body : Buffer.from(body), extra);
}

export function r2Delete(key) {
  return signed('DELETE', key, '', {});
}
 
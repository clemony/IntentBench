import { createHash, createPublicKey, randomBytes, randomUUID, verify } from 'node:crypto';
import { mkdtemp, mkdir, readFile, rename, rmdir, writeFile } from 'node:fs/promises';
import { createServer } from 'node:http';
import { homedir } from 'node:os';
import { join } from 'node:path';
import { Readable } from 'node:stream';
import { createInterface } from 'node:readline';
import { fileURLToPath } from 'node:url';

const issuer = 'https://auth.openai.com';
const resource = 'https://api.openai.com/v1';
const tokenEndpoint = `${issuer}/api/accounts/oauth/token`;
const planScope = 'chatgpt.tokens.use.direct';
const scopes = `openid profile email offline_access resource.invoke ${planScope}`;
const directory = join(homedir(), '.config', 'intentbench', 'chatgpt');
const sessionFile = join(directory, 'session.json');
const solModels = ['gpt-5.6-sol', 'gpt-6-sol', 'gpt-6.1-sol', 'gpt-6.2-sol'];

async function request(url, options, operation) {
  const response = await fetch(url, {
    ...options,
    redirect: 'error',
    signal: AbortSignal.timeout(120_000),
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const code = body?.error?.code ?? body?.error;
    const detail = typeof code === 'string' && /^[a-z_0-9-]+$/i.test(code) ? `, ${code}` : '';
    throw new Error(`${operation} failed (HTTP ${response.status}${detail}).`);
  }
  return response;
}

async function tokenRequest(fields) {
  const response = await request(tokenEndpoint, {
    method: 'POST',
    body: new URLSearchParams({ ...fields, resource }),
  }, 'OAuth token exchange');
  return response.json();
}

async function loadSession() {
  return readFile(sessionFile, 'utf8').then(JSON.parse).catch(error => {
    if (error.code === 'ENOENT') return null;
    throw error;
  });
}

async function saveSession(session) {
  const temporaryDirectory = await mkdtemp(join(directory, 'session-'));
  const temporaryFile = join(temporaryDirectory, 'credentials');
  await writeFile(temporaryFile, JSON.stringify(session), { mode: 0o600 });
  await rename(temporaryFile, sessionFile);
  await rmdir(temporaryDirectory);
}

function updateSession(session, tokens) {
  const granted = tokens.scope ?? session.scope ?? '';
  if (!granted.split(/\s+/).includes(planScope)) {
    throw new Error('ChatGPT plan usage was not granted. Approve plan usage during sign-in.');
  }
  if (!tokens.access_token || !tokens.refresh_token || !Number.isFinite(tokens.expires_in)) {
    throw new Error('OpenAI returned an incomplete OAuth session.');
  }
  return {
    ...session,
    accessToken: tokens.access_token,
    refreshToken: tokens.refresh_token,
    scope: granted,
    expiresAt: Date.now() + tokens.expires_in * 1000,
  };
}

async function validateIdentity(token, clientId, nonce) {
  const [header, payload, signature, extra] = (token ?? '').split('.');
  if (!header || !payload || !signature || extra !== undefined) {
    throw new Error('OpenAI returned a malformed ID token.');
  }
  const decode = value => JSON.parse(Buffer.from(value, 'base64url').toString('utf8'));
  const { alg, kid } = decode(header);
  if (alg !== 'RS256' || typeof kid !== 'string') throw new Error('Unexpected ID token signing algorithm.');
  const response = await request(`${issuer}/.well-known/jwks.json`, {}, 'Signing key lookup');
  const { keys } = await response.json();
  const jwk = keys.find(key => key.kid === kid && key.kty === 'RSA');
  if (!jwk || !verify('RSA-SHA256', Buffer.from(`${header}.${payload}`),
    createPublicKey({ key: jwk, format: 'jwk' }), Buffer.from(signature, 'base64url'))) {
    throw new Error('OpenAI ID token signature verification failed.');
  }
  const claims = decode(payload);
  const audiences = Array.isArray(claims.aud) ? claims.aud : [claims.aud];
  if (claims.iss !== issuer || audiences.length !== 1 || audiences[0] !== clientId ||
      !Number.isFinite(claims.exp) || claims.exp * 1000 <= Date.now() ||
      claims.nonce !== nonce || typeof claims.sub !== 'string' || !claims.sub) {
    throw new Error('OpenAI ID token claims did not match the pending sign-in.');
  }
  return claims.sub;
}

async function login(existing) {
  const freshSecret = () => randomBytes(32).toString('base64url');
  const state = freshSecret();
  const nonce = freshSecret();
  const verifier = freshSecret();
  const hostFile = join(directory, 'host-id');
  await writeFile(hostFile, `urn:uuid:${randomUUID()}`, { flag: 'wx', mode: 0o600 }).catch(error => {
    if (error.code !== 'EEXIST') throw error;
  });
  const hostId = await readFile(hostFile, 'utf8');
  const params = new URLSearchParams({
    client_id: existing?.clientId ?? 'dynamic_agent_client',
    ext_agent_host_id: hostId,
    response_type: 'code',
    scope: scopes,
    resource,
    state,
    nonce,
    code_challenge_method: 'S256',
    code_challenge: createHash('sha256').update(verifier).digest('base64url'),
  });
  if (!existing) params.set('agent_name_hint', 'IntentBench');

  const server = createServer();
  await new Promise((resolve, reject) => {
    server.once('error', reject);
    server.listen(0, '127.0.0.1', resolve);
  });
  const origin = `http://127.0.0.1:${server.address().port}`;
  const redirectUri = `${origin}/auth/callback`;
  params.set('redirect_uri', redirectUri);
  const authorizeUrl = `${issuer}/api/accounts/authorize?${params}`;

  try {
    const result = new Promise((resolve, reject) => {
      let callbackReceived = false;
      server.on('request', async (incoming, outgoing) => {
        outgoing.setHeader('Cache-Control', 'no-store');
        outgoing.setHeader('Referrer-Policy', 'no-referrer');
        outgoing.setHeader('Content-Type', 'text/plain; charset=utf-8');
        if (incoming.method !== 'GET' || incoming.headers.host !== new URL(origin).host) {
          outgoing.writeHead(400).end('Invalid sign-in request.');
          return;
        }
        const url = new URL(incoming.url, origin);
        if (url.pathname === '/') {
          outgoing.setHeader('Content-Type', 'text/html; charset=utf-8');
          outgoing.end('<!doctype html><meta charset="utf-8"><title>IntentBench</title>' +
            '<h1>IntentBench</h1><p>Connect your ChatGPT plan to the local benchmark.</p>' +
            '<p><a href="/authorize">Continue with ChatGPT</a></p>');
          return;
        }
        if (url.pathname === '/authorize') {
          outgoing.writeHead(302, { Location: authorizeUrl }).end();
          return;
        }
        const query = url.searchParams;
        if (url.pathname !== '/auth/callback' || query.get('state') !== state || callbackReceived) {
          outgoing.writeHead(400).end('Invalid or expired sign-in callback.');
          return;
        }
        callbackReceived = true;
        try {
          if (query.has('error')) throw new Error('OpenAI returned an authorization error or consent was declined.');
          const clientId = query.get('client_id') ?? existing?.clientId;
          const code = query.get('code');
          if (!clientId || !code || (existing && clientId !== existing.clientId)) {
            throw new Error('OpenAI returned an incomplete or mismatched OAuth callback.');
          }
          const tokens = await tokenRequest({
            grant_type: 'authorization_code',
            client_id: clientId,
            code,
            code_verifier: verifier,
            redirect_uri: redirectUri,
          });
          const subject = await validateIdentity(tokens.id_token, clientId, nonce);
          if (existing && subject !== existing.subject) throw new Error('Select the originally authorized ChatGPT account.');
          const session = updateSession({ clientId, subject }, tokens);
          await saveSession(session);
          outgoing.end('IntentBench is connected. You can close this tab.');
          resolve(session);
        } catch (error) {
          outgoing.writeHead(400).end('IntentBench could not complete sign-in. Check the terminal.');
          reject(error);
        }
      });
    });
    console.log(`Sign-in page: ${origin}/`);
    const timeout = setTimeout(() => server.emit('signinTimeout'), 10 * 60_000);
    try {
      return await Promise.race([result, new Promise((_, reject) => {
        server.once('signinTimeout', () => reject(new Error('ChatGPT sign-in timed out.')));
      })]);
    } finally {
      clearTimeout(timeout);
    }
  } finally {
    server.close();
  }
}

export async function getPlanAccessToken(minValidityMs = 60_000) {
  const existing = await loadSession();
  if (!existing) throw new Error('Run the login command to connect your ChatGPT plan.');
  if (existing.expiresAt > Date.now() + minValidityMs) return existing.accessToken;
  // The refresh token rotates. Hold an exclusive directory until the replacement is saved.
  const lock = join(directory, 'refresh-lock');
  try {
    await mkdir(lock, { mode: 0o700 });
  } catch (error) {
    if (error.code === 'EEXIST') throw new Error('Another IntentBench process is refreshing the session.');
    throw error;
  }
  try {
    const session = await loadSession();
    if (session.expiresAt > Date.now() + minValidityMs) return session.accessToken;
    const tokens = await tokenRequest({
      grant_type: 'refresh_token',
      client_id: session.clientId,
      refresh_token: session.refreshToken,
    });
    const renewed = updateSession(session, tokens);
    await saveSession(renewed);
    return renewed.accessToken;
  } finally {
    await rmdir(lock);
  }
}

async function printModels(token) {
  const response = await request(`${resource}/models`, {
    headers: { Authorization: `Bearer ${token}` },
  }, 'Subscription model catalog');
  const { models } = await response.json();
  if (!Array.isArray(models)) throw new Error('OpenAI did not return a subscription model catalog.');
  const visible = models.filter(model => model.visibility === 'list');
  console.table(visible.map(({ slug, display_name }) => ({ model: slug, name: display_name })));
  return new Set(visible.map(model => model.slug));
}

async function probeModel(model, token) {
  const response = await request(`${resource}/responses`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
    body: JSON.stringify({
      model,
      input: [{ role: 'user', content: 'Reply with exactly the word OK.' }],
      reasoning: { effort: 'medium' },
      store: false,
      stream: true,
    }),
  }, `Responses probe for ${model}`);
  const lines = createInterface({ input: Readable.fromWeb(response.body) });
  try {
    for await (const line of lines) {
      if (!line.startsWith('data: ') || line === 'data: [DONE]') continue;
      const event = JSON.parse(line.slice(6));
      if (event.type === 'response.completed') {
        const result = event.response;
        const text = result.output.flatMap(item => item.content ?? [])
          .filter(part => part.type === 'output_text').map(part => part.text).join('');
        const confirmation = text.trim() === 'OK' ? 'expected answer' : 'unexpected answer';
        console.log(`${model}: completed as ${result.model} (${confirmation})`);
        return text.trim() === 'OK' && (result.model === model || result.model.startsWith(`${model}-20`));
      }
      if (['response.failed', 'response.incomplete', 'error'].includes(event.type)) {
        throw new Error(`OpenAI returned ${event.type}.`);
      }
    }
    throw new Error('The response stream ended before completion.');
  } finally {
    lines.close();
  }
}

async function main(command) {
  if (!['login', 'models', 'probe'].includes(command)) {
    throw new Error('Usage: node chatgpt_oauth.mjs login|models|probe');
  }
  await mkdir(directory, { recursive: true, mode: 0o700 });
  if (command === 'login') {
    const session = await login(await loadSession());
    await printModels(session.accessToken);
    return;
  }
  const token = await getPlanAccessToken();
  const listed = await printModels(token);
  if (command !== 'probe') return;
  for (const model of solModels) {
    if (!listed.has(model)) {
      console.log(`${model}: absent from the subscription catalog`);
      process.exitCode = 1;
      continue;
    }
    try {
      if (!await probeModel(model, token)) process.exitCode = 1;
    } catch (error) {
      console.error(`${model}: ${error.message}`);
      process.exitCode = 1;
    }
  }
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  main(process.argv[2]).catch(error => {
    console.error(error.message);
    process.exitCode = 1;
  });
}

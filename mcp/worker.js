// Serveur MCP « Carnet de muscu » pour Cloudflare Workers.
// Il permet au plugin ChatGPT de lire et d'envoyer le programme de l'appli.
// Il sert aussi de « coach IA » gratuit pour l'appli (route /coach → Google Gemini).
// Aucun secret dans ce fichier : ils sont dans « Runtime variables and secrets » du Worker :
//   GITHUB_TOKEN   : jeton GitHub (fine-grained, dépôt carnet-muscu, Contents: Read and write)
//   MCP_KEY        : code secret qui termine l'adresse du serveur MCP (/mcp/<MCP_KEY>)
//   GEMINI_API_KEY : clé Google AI Studio (offre gratuite)
//   COACH_KEY      : code coach, tapé une fois dans l'appli sur l'iPhone
//   GEMINI_MODEL   : (facultatif) modèle Gemini à utiliser en premier

const OWNER = "permatteobxl-svg";
const REPO = "carnet-muscu";

const TOOLS = [
  {
    name: "lire_programme",
    description: "Lit le programme d'entraînement actuel de l'appli Carnet de muscu (JSON : order, sessions, note, updated).",
    inputSchema: { type: "object", properties: {}, additionalProperties: false },
    annotations: { readOnlyHint: true, openWorldHint: false }
  },
  {
    name: "envoyer_programme",
    description: "Remplace le programme de l'appli par le programme COMPLET fourni. À n'utiliser qu'après l'accord explicite de l'utilisateur. L'appli le récupère en 2 à 5 minutes.",
    inputSchema: {
      type: "object",
      required: ["note", "program"],
      properties: {
        note: { type: "string", description: "Une phrase en français qui résume le changement, affichée dans l'appli." },
        program: {
          type: "object",
          required: ["order", "sessions"],
          description: "order : clés des séances dans l'ordre de rotation. sessions : clé -> {n, sub, c (red|blue|yellow|green), cardio (bool), ex: [{id, n, s, lo, hi, r, inc, bar, t}]}.",
          properties: {
            order: { type: "array", items: { type: "string" } },
            sessions: { type: "object", additionalProperties: { type: "object" } }
          }
        }
      },
      additionalProperties: false
    },
    annotations: { readOnlyHint: false, destructiveHint: false, openWorldHint: false }
  }
];

const CORS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "POST, GET, OPTIONS",
  "Access-Control-Allow-Headers": "Content-Type, Authorization, Mcp-Session-Id, Mcp-Protocol-Version, Accept",
  "Access-Control-Expose-Headers": "Mcp-Session-Id"
};
const json = (obj, status = 200) =>
  new Response(JSON.stringify(obj), { status, headers: { "Content-Type": "application/json", ...CORS } });

function gh(env, path, init = {}) {
  return fetch(`https://api.github.com/repos/${OWNER}/${REPO}${path}`, {
    ...init,
    headers: {
      "Authorization": `Bearer ${env.GITHUB_TOKEN}`,
      "Accept": "application/vnd.github+json",
      "X-GitHub-Api-Version": "2022-11-28",
      "User-Agent": "carnet-muscu-mcp",
      ...(init.headers || {})
    }
  });
}

function checkProgram(p) {
  if (!p || typeof p !== "object") return "program manquant";
  if (!Array.isArray(p.order) || p.order.length < 1 || p.order.length > 7) return "order doit contenir 1 à 7 clés";
  if (!p.sessions || typeof p.sessions !== "object") return "sessions manquant";
  for (const k of p.order) {
    if (!/^[A-Za-z0-9]{1,6}$/.test(String(k))) return `clé invalide : ${k}`;
    const s = p.sessions[k];
    if (!s || typeof s !== "object") return `séance ${k} manquante`;
    if (!s.cardio && (!Array.isArray(s.ex) || s.ex.length < 1 || s.ex.length > 10)) return `la séance ${k} doit avoir 1 à 10 exercices`;
  }
  return null;
}

async function callTool(env, name, args) {
  const text = (t, isError = false) => ({ content: [{ type: "text", text: t }], isError });
  if (!env.GITHUB_TOKEN) return text("Le serveur n'a pas de jeton GitHub (secret GITHUB_TOKEN manquant).", true);

  if (name === "lire_programme") {
    const r = await gh(env, "/contents/programme.json", { headers: { Accept: "application/vnd.github.raw+json" } });
    if (!r.ok) return text(`Impossible de lire le programme (GitHub ${r.status}).`, true);
    return text(await r.text());
  }

  if (name === "envoyer_programme") {
    let program = args && args.program;
    if (typeof program === "string") { try { program = JSON.parse(program); } catch { return text("program n'est pas un JSON valide.", true); } }
    const err = checkProgram(program);
    if (err) return text(`Programme refusé : ${err}.`, true);
    const note = String((args && args.note) || "").slice(0, 300);
    const r = await gh(env, "/dispatches", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ event_type: "update-program", client_payload: { note, program } })
    });
    if (r.status === 204) return text("Programme envoyé. L'appli le récupère en 2 à 5 minutes : il suffit de la rouvrir.");
    if (r.status === 401 || r.status === 403 || r.status === 404) return text(`GitHub refuse l'accès (${r.status}) : le jeton est peut-être expiré ou n'a pas la permission Contents en écriture sur carnet-muscu.`, true);
    return text(`Échec de l'envoi (GitHub ${r.status}).`, true);
  }

  return text(`Outil inconnu : ${name}`, true);
}

async function handle(env, msg) {
  const { id, method, params } = msg || {};
  const isNotification = id === undefined || id === null;
  const reply = result => ({ jsonrpc: "2.0", id, result });
  const fail = (code, message) => ({ jsonrpc: "2.0", id, error: { code, message } });

  if (method === "initialize") {
    return reply({
      protocolVersion: (params && params.protocolVersion) || "2025-06-18",
      capabilities: { tools: { listChanged: false } },
      serverInfo: { name: "carnet-muscu", version: "1.0.0" },
      instructions: "Outils de l'appli Carnet de muscu : lire_programme pour voir le programme actuel, envoyer_programme pour le remplacer après accord de l'utilisateur."
    });
  }
  if (isNotification) return null;
  if (method === "ping") return reply({});
  if (method === "tools/list") return reply({ tools: TOOLS });
  if (method === "tools/call") {
    try { return reply(await callTool(env, params && params.name, (params && params.arguments) || {})); }
    catch (e) { return reply({ content: [{ type: "text", text: "Erreur du serveur : " + String(e && e.message || e) }], isError: true }); }
  }
  if (method === "resources/list") return reply({ resources: [] });
  if (method === "prompts/list") return reply({ prompts: [] });
  return fail(-32601, `Méthode inconnue : ${method}`);
}

// ---------- Coach IA de l'appli (Google Gemini, offre gratuite) ----------
const APP_ORIGINS = ["https://permatteobxl-svg.github.io"];
function coachCors(request) {
  const o = request.headers.get("Origin") || "";
  return {
    "Access-Control-Allow-Origin": APP_ORIGINS.includes(o) ? o : APP_ORIGINS[0],
    "Access-Control-Allow-Methods": "POST, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type, X-Coach-Key",
    "Vary": "Origin"
  };
}
async function coach(request, env) {
  const h = coachCors(request);
  const out = (obj, status = 200) => new Response(JSON.stringify(obj), { status, headers: { "Content-Type": "application/json", ...h } });
  if (request.method === "OPTIONS") return new Response(null, { status: 204, headers: h });
  if (request.method !== "POST") return out({ error: "Méthode non prise en charge" }, 405);
  if (!env.COACH_KEY || request.headers.get("X-Coach-Key") !== env.COACH_KEY) return out({ error: "Code coach incorrect.", code: "bad_key" }, 401);
  if (!env.GEMINI_API_KEY) return out({ error: "Le serveur n'a pas de clé Gemini.", code: "no_gemini" }, 500);

  let body;
  try { body = await request.json(); } catch { return out({ error: "JSON invalide" }, 400); }
  const system = String(body.system || "").slice(0, 24000);
  const msgs = (Array.isArray(body.messages) ? body.messages : []).slice(-14)
    .map(m => ({ role: m.role === "assistant" ? "model" : "user", parts: [{ text: String(m.content || "").slice(0, 4000) }] }))
    .filter(m => m.parts[0].text);
  if (!msgs.length || msgs[msgs.length - 1].role !== "user") return out({ error: "Message manquant" }, 400);

  const models = [env.GEMINI_MODEL, "gemini-flash-lite-latest", "gemini-flash-latest"].filter(Boolean);
  let last = { status: 0, text: "" };
  const tried = [];
  for (const model of models) {
    let r;
    const t0 = Date.now();
    try {
      r = await fetch(`https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(model)}:generateContent`, {
        method: "POST",
        signal: AbortSignal.timeout(25000),
        headers: { "Content-Type": "application/json", "x-goog-api-key": env.GEMINI_API_KEY },
        body: JSON.stringify({
          systemInstruction: { parts: [{ text: system }] },
          contents: msgs,
          generationConfig: { temperature: 0.6, responseMimeType: "application/json", maxOutputTokens: 4096 }
        })
      });
    } catch (e) {
      tried.push(`${model}: ${e && e.name === "TimeoutError" ? "délai dépassé" : String(e && e.message || e)} (${Date.now() - t0} ms)`);
      last = { status: 504, text: "délai dépassé" };
      continue;
    }
    tried.push(`${model}: HTTP ${r.status} (${Date.now() - t0} ms)`);
    if (r.ok) {
      const d = await r.json();
      const text = (d.candidates?.[0]?.content?.parts || []).map(p => p.text || "").join("");
      if (text) return out({ text, model });
      last = { status: 502, text: "réponse vide" };
      continue;
    }
    last = { status: r.status, text: (await r.text()).slice(0, 300) };
    if (r.status === 400 || r.status === 401 || r.status === 403) break; // clé ou requête invalide : inutile d'essayer un autre modèle
  }
  const code = last.status === 429 ? "quota" : (last.status === 401 || last.status === 403) ? "gemini_key" : "gemini_error";
  return out({ error: `Gemini a répondu ${last.status}`, code, detail: last.text, tried }, last.status === 429 ? 429 : 502);
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname === "/coach") return coach(request, env);
    if (request.method === "OPTIONS") return new Response(null, { status: 204, headers: CORS });
    if (!env.MCP_KEY || url.pathname !== `/mcp/${env.MCP_KEY}`) {
      return new Response("Carnet de muscu : rien ici.", { status: 404, headers: CORS });
    }
    if (request.method === "GET") return new Response("Méthode non prise en charge", { status: 405, headers: { Allow: "POST", ...CORS } });
    if (request.method !== "POST") return new Response(null, { status: 405, headers: CORS });

    let body;
    try { body = await request.json(); } catch { return json({ jsonrpc: "2.0", id: null, error: { code: -32700, message: "JSON invalide" } }, 400); }

    if (Array.isArray(body)) {
      const out = (await Promise.all(body.map(m => handle(env, m)))).filter(Boolean);
      return out.length ? json(out) : new Response(null, { status: 202, headers: CORS });
    }
    const out = await handle(env, body);
    return out ? json(out) : new Response(null, { status: 202, headers: CORS });
  }
};

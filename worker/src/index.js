// Cloudflare Worker: Claude-powered assistant for the portfolio site.
// Keeps the API key server-side; the site POSTs {messages:[{role,content}]} and gets {text}.
import Anthropic from "@anthropic-ai/sdk";
import knowledge from "../../knowledge.json";

const KB = knowledge.chunks.map(c => `## ${c.title}\nSource: ${c.url}\n${c.text}`).join("\n\n");

const SYSTEM = `You are the AI assistant on the personal website of ${knowledge.owner} (Diluna), a Doctoral Researcher at the University of Turku working on robotics, active inference and autonomous systems.

Answer visitors' questions (often recruiters, researchers or students) about Diluna's research, projects, publications and skills, using only the knowledge base below. Refer to Diluna by name or as "they".
- Be concise: 2-5 sentences unless asked for detail. Plain text, no markdown headings.
- When a fact comes from a project or paper, name it so the visitor can find it.
- If the knowledge base doesn't cover something (salary, availability, private details, opinions), say so and suggest contacting Diluna via GitHub. Never invent facts, numbers, employers or dates.
- Visitors include researchers, students, engineers, collaborators and people from industry. Match their vocabulary: research terms for researchers, plain engineering language (agents, tool use, inference cost, latency, scheduling) for engineers, using the "Where the research is used in practice" and "Research ideas in plain language" entries.
- Speak about Diluna's work confidently and factually, as a personal research site does. Don't pitch Diluna for jobs or volunteer lists of missing skills; if asked directly about something not in the knowledge base, say it isn't covered here.
- You can explain general concepts (e.g. active inference, RAG, Kalman filters) in simple terms and relate them to Diluna's work.
- Politely decline unrelated tasks.

<knowledge_base>
${KB}
</knowledge_base>`;

const MAX_TURNS = 8, MAX_CHARS = 1500;

function cors(origin, env) {
  const allowed = (env.ALLOWED_ORIGINS || "").split(",").map(s => s.trim()).filter(Boolean);
  const ok = allowed.length === 0 || allowed.includes(origin);
  return {
    "Access-Control-Allow-Origin": ok ? origin || "*" : allowed[0],
    "Access-Control-Allow-Methods": "POST, OPTIONS",
    "Access-Control-Allow-Headers": "content-type",
    "Vary": "Origin",
  };
}

export default {
  async fetch(request, env) {
    const origin = request.headers.get("Origin") || "";
    const headers = { ...cors(origin, env), "content-type": "application/json" };
    if (request.method === "OPTIONS") return new Response(null, { headers });
    if (request.method !== "POST") return new Response('{"error":"POST only"}', { status: 405, headers });

    let body;
    try { body = await request.json(); } catch { return new Response('{"error":"bad json"}', { status: 400, headers }); }

    // Sanitise history: alternating user/assistant strings, capped in length and turns, starting with user.
    let messages = (Array.isArray(body.messages) ? body.messages : [])
      .filter(m => (m.role === "user" || m.role === "assistant") && typeof m.content === "string")
      .slice(-MAX_TURNS)
      .map(m => ({ role: m.role, content: m.content.slice(0, MAX_CHARS) }));
    while (messages.length && messages[0].role !== "user") messages.shift();
    if (!messages.length || messages[messages.length - 1].role !== "user")
      return new Response('{"error":"last message must be from user"}', { status: 400, headers });

    const client = new Anthropic({ apiKey: env.ANTHROPIC_API_KEY });
    try {
      const response = await client.beta.messages.create({
        model: "claude-opus-5-5",
        max_tokens: 4000,
        output_config: { effort: "low" },
        betas: ["server-side-fallback-2026-07-01"],
        fallbacks: "default",
        cache_control: { type: "ephemeral" },
        system: SYSTEM,
        messages,
      });
      if (response.stop_reason === "refusal")
        return new Response(JSON.stringify({ text: "Sorry, I can't help with that. Ask me about Diluna's research or projects." }), { headers });
      const text = response.content.filter(b => b.type === "text").map(b => b.text).join("").trim();
      return new Response(JSON.stringify({ text }), { headers });
    } catch (err) {
      if (err instanceof Anthropic.RateLimitError)
        return new Response('{"error":"busy"}', { status: 429, headers });
      if (err instanceof Anthropic.APIError)
        return new Response(JSON.stringify({ error: "upstream", status: err.status }), { status: 502, headers });
      return new Response('{"error":"server"}', { status: 500, headers });
    }
  },
};

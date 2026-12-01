# Diluna Warnakulasuriya — personal research site

Live at https://diluna98.github.io. A single page (`index.html`, no build step) with:

1. **AI agent**: answers questions about my research, papers, code and skills, pointing at real files. It runs on an open model in my own Cloudflare Worker. Without the Worker the site falls back to **search mode** (in-browser search over the same knowledge, free).
2. **Live lab**: four small agents running in the browser (source search, intent reading, attention on a budget, adaptive belief resolution).
3. **Research, systems and applications**: papers (published and under review), projects with their demos, and where the work applies.

## How the agent knows things
| File | What it is | Edit by hand? |
|---|---|---|
| `knowledge.json` | Profile, papers, research summaries | **Yes**: edit this to change what the AI says about me |
| `agent-pack.json` | Everything above **plus** every public repo: READMEs, file list, dependencies, imports, functions, docstrings, and a skill → evidence map (e.g. ROS 2 → the TurtleBot runtime files) | No, it's generated |
| `scripts/build_knowledge.py` | Builds `agent-pack.json` (reads code with `ast`, never runs it) | Only to add skill rules |
| `.github/workflows/knowledge.yml` | Rebuilds the pack every Monday, whenever `knowledge.json` changes, or on demand (Actions → *Refresh AI knowledge pack* → *Run workflow*) | No |

So after pushing new code to any repo, the agent learns about it by the next Monday, or immediately if you run the workflow.

The agent's tools: `find_skill_evidence` (with related skills when something isn't found), `search_knowledge`, `search_code`, `read_file` (opens the actual file on GitHub) and `list_repositories`.

## Deploy the agent (Cloudflare dashboard, nothing to install)
1. Sign in at https://dash.cloudflare.com (a free account works).
2. **Workers & Pages → Create → Create Worker**, name it `diluna-portfolio-agent`, click **Deploy**.
3. **Edit code**: replace everything with the contents of `worker/src/index.js`, then **Deploy**.
4. **Settings → Bindings → Add → Workers AI**, variable name `AI`. Save.
5. **Settings → Variables and Secrets → Add** (type *Text*): `ALLOWED_ORIGINS` = `https://diluna98.github.io`. Save and deploy.
6. Copy the Worker URL (`https://diluna-portfolio-agent.<your-subdomain>.workers.dev`) and set it as `CONFIG.AI_ENDPOINT` near the top of the `<script>` in `index.html`.

Optional variables: `MODEL` (default `@cf/zai-org/glm-4.7-flash`), `PACK_URL` (default `https://diluna98.github.io/agent-pack.json`).

**Cost**: Workers AI has a free daily allowance; a personal site normally stays inside it. If it runs out, the site quietly falls back to search mode until the next day. The Worker also limits each visitor to 20 questions per 10 minutes.

Command-line alternative (needs Node.js): `cd worker && npx wrangler login && npx wrangler deploy`.

## Preview locally
```
python -m http.server 8000
```
Then open http://localhost:8000.

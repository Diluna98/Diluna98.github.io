# Diluna Warnakulasuriya — portfolio site

A single-page site with three interactive features instead of a bio:

1. **AI assistant**: answers questions about my research and code, citing sources. Without a backend it runs in *retrieval mode* (BM25 search over `knowledge.json`, entirely in the browser, free). With the Worker deployed, it uses Claude.
2. **Live lab**: an active-inference agent searches for a hidden RSSI source in the browser and shows its belief, entropy, surprise and expected free energy per action.
3. **Applications and overlap**: shows where the research is useful (agentic AI, efficient inference, robotics), and lets visitors paste a project idea to find the related code or papers.

## Files
- `index.html`: the whole site (no build step)
- `knowledge.json`: facts the assistant may use. **Edit this to update what the AI knows.**
- `worker/`: Cloudflare Worker that proxies Claude so the API key stays secret

## Publish on GitHub Pages
1. Create a repo named `Diluna98.github.io`.
2. Add `index.html` and `knowledge.json` at the root and push.
3. The site is live at https://diluna98.github.io after about a minute.

## Turn on Claude answers (optional)
```
cd worker
npm install
npx wrangler login
npx wrangler secret put ANTHROPIC_API_KEY
npx wrangler deploy
```
Copy the printed `*.workers.dev` URL into `CONFIG.AI_ENDPOINT` near the top of the `<script>` in `index.html`.
`ALLOWED_ORIGINS` in `wrangler.toml` limits which sites can call it. Set a spend limit in the Anthropic Console, and consider adding Cloudflare rate limiting to the Worker route.

## Preview locally
```
python -m http.server 8000
```
Then open http://localhost:8000 (opening the file directly blocks loading `knowledge.json`).

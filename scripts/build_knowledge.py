"""Build agent-pack.json: everything the website's AI agent knows about Diluna.

Reads every public, non-fork repository of the GitHub user (READMEs, file tree,
dependencies, Python imports / functions / docstrings), combines it with the
hand-written profile and papers in knowledge.json, and derives a skill -> evidence
map that points at real files.

Code is only parsed (ast), never executed. Archives are read in memory.

Usage:  python -I scripts/build_knowledge.py            (set GITHUB_TOKEN to avoid rate limits)
"""
import ast, io, json, os, re, sys, tarfile, urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timezone

USER = "Diluna98"
SKIP_REPOS = {"Diluna98.github.io"}          # the website itself is not evidence of skills
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "agent-pack.json")
TOKEN = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")

def api(url, raw=False):
    req = urllib.request.Request(url if url.startswith("http") else "https://api.github.com" + url,
                                 headers={"Accept": "application/vnd.github+json", "User-Agent": "agent-pack-builder"})
    if TOKEN: req.add_header("Authorization", "Bearer " + TOKEN)
    with urllib.request.urlopen(req, timeout=60) as r:
        data = r.read()
    return data if raw else json.loads(data)

# ---------- skill rules ----------
IMPORT_SKILLS = {
    "torch": "PyTorch", "numpy": "NumPy", "scipy": "SciPy", "matplotlib": "Matplotlib (visualisation)",
    "pandas": "pandas", "sklearn": "scikit-learn", "yaml": "YAML configuration", "pytest": "pytest (automated testing)",
    "hypothesis": "Property-based testing", "rank_bm25": "BM25 retrieval", "sentence_transformers": "Sentence embeddings",
    "faiss": "Vector search (FAISS)", "chromadb": "Vector database (Chroma)", "ollama": "Ollama (local LLM serving)",
    "openai": "OpenAI-compatible LLM APIs", "transformers": "Hugging Face Transformers", "fitz": "PDF processing",
    "pymupdf": "PDF processing", "pypdf": "PDF processing", "pdfplumber": "PDF processing", "pynvml": "NVIDIA GPU telemetry (NVML)",
    "psutil": "System monitoring", "cv2": "OpenCV (computer vision)", "PIL": "Image processing (Pillow)",
    "gymnasium": "RL environments (Gymnasium)", "gym": "RL environments (Gym)", "jax": "JAX", "tensorflow": "TensorFlow",
    "fastapi": "FastAPI (web APIs)", "flask": "Flask (web APIs)", "requests": "HTTP clients", "httpx": "HTTP clients",
    "multiprocessing": "Parallel computing", "concurrent": "Parallel computing", "numba": "Numba (JIT acceleration)",
    "cupy": "CuPy (GPU arrays)", "networkx": "Graph algorithms (NetworkX)", "filterpy": "Kalman filtering",
    "mlflow": "MLflow (experiment tracking)", "ultralytics": "YOLO object detection (Ultralytics)", "uvicorn": "FastAPI (web APIs)", "triton": "Triton GPU kernels",
    "rclpy": "ROS 2", "rospy": "ROS", "nav_msgs": "ROS 2", "geometry_msgs": "ROS 2", "std_msgs": "ROS 2", "mujoco": "MuJoCo simulation", "pybullet": "PyBullet simulation",
    "typer": "Command-line tools", "click": "Command-line tools", "argparse": "Command-line tools",
    "logging": "Structured logging", "pydantic": "Data validation (Pydantic)", "sqlite3": "SQLite", "asyncio": "Async programming",
    "imageio": "Animation rendering", "dataclasses": "Dataclasses / typed Python", "typing": "Type hints",
    "unittest": "unittest (automated testing)", "joblib": "Parallel computing", "seaborn": "Seaborn (visualisation)",
    "statsmodels": "Statistics (statsmodels)", "sympy": "Symbolic maths (SymPy)", "flask_restful": "Flask (web APIs)",
}
TEXT_SKILLS = [  # regex over source code (case-insensitive) -> skill
    (r"nvidia-smi|nvml", "NVIDIA GPU telemetry (NVML)"), (r"\bkalman\b", "Kalman filtering"),
    (r"free[_ ]energy|\bvfe\b|\befe\b", "Active inference"), (r"\bpomdp\b", "POMDPs"),
    (r"q[-_ ]?learning|fitted[_ ]q|\bfqi\b", "Reinforcement learning"), (r"reciprocal[_ ]rank|\brrf\b", "Reciprocal Rank Fusion"),
    (r"\bbm25\b", "BM25 retrieval"), (r"trilaterat", "Trilateration / localisation"), (r"path[_ ]loss", "Radio propagation modelling"),
    (r"receding[_ ]horizon", "Receding-horizon planning"), (r"value[_ ]of[_ ]information", "Value of information"),
    (r"\bensemble\b", "Model ensembles / uncertainty"), (r"jensen[_-]?shannon", "Information theory"),
    (r"fisher[_ ]information", "Information theory"), (r"\brssi\b", "RSSI / radio sensing"),
    (r"benchmark", "Benchmarking"), (r"regression[_ ]detect|detect[_ ]regression", "Performance regression detection"),
    (r"tool[_ ]call|function[_ ]call", "LLM tool calling"), (r"\bdirichlet\b", "Bayesian parameter learning"),
    (r"\bfranka\b|\bpanda\b", "Franka Emika Panda robot"), (r"\bollama\b", "Ollama (local LLM serving)"),
    (r"turtlebot", "TurtleBot (real mobile robot)"), (r"\bodometry\b|nav_msgs", "Robot odometry & navigation"),
    (r"\bmlflow\b|experiment tracking", "MLOps"), (r"remediation|incident", "AI operations: incident diagnosis and recovery"),
    (r"\bslurm\b|\bsbatch\b|\bsqueue\b", "Slurm (job scheduling)"), (r"fused[_ ]kernel|@triton\.jit", "Triton GPU kernels"),
    (r"claim[_ ]audit|evidence[_ ]grounding|grounded[_ ]investigation", "LLM output grounding and claim auditing"),
    (r"investigator[_ ]evaluation|agent[_ ]evaluation", "Agent evaluation"),
    (r"operator[_ ]approv|approval[_ ]gate|human[- ]in[- ]the[- ]loop", "Human-in-the-loop approval"),
    (r"\bqwen", "Qwen models"), (r"embedding", "Embeddings / semantic search"), (r"\bchunk", "Document chunking"),
]
FILE_SKILLS = [  # regex over path -> skill
    (r"(^|/)Dockerfile$", "Docker"), (r"(^|/)(docker-)?compose(\.[\w-]+)?\.ya?ml$", "Docker Compose"), (r"^\.github/workflows/.+\.ya?ml$", "GitHub Actions CI"),
    (r"(^|/)pyproject\.toml$", "Python packaging"), (r"(^|/)setup\.(py|cfg)$", "Python packaging"),
    (r"\.(cpp|cc|hpp|hh)$", "C++"), (r"\.c$", "C"), (r"\.rs$", "Rust"), (r"\.go$", "Go"), (r"(^|/)CMakeLists\.txt$", "CMake"),
    (r"(^|/)package\.xml$|\.launch(\.py)?$", "ROS"), (r"\.ipynb$", "Jupyter notebooks"), (r"(^|/)Makefile$", "Make"),
    (r"\.pre-commit-config\.yaml$", "pre-commit hooks"), (r"(^|/)tox\.ini$", "tox"), (r"(^|/)mkdocs\.ya?ml$", "MkDocs documentation"),
    (r"(^|/)docs/conf\.py$", "Sphinx documentation"), (r"(^|/)tests?/", "Automated testing"), (r"\.(ts|tsx)$", "TypeScript"),
    (r"\.js$", "JavaScript"), (r"\.sh$", "Shell scripting"), (r"\.ps1$", "PowerShell scripting"),
]
# skills shown by papers and lab work rather than code
PAPER_SKILLS = {
    "Wireless power transfer": "ICUMT 2022 paper on wireless power transfer for a BLE IoT device",
    "Bluetooth Low Energy": "ICUMT 2022 paper (BLE device energy performance)",
    "IoT / edge devices": "ICUMT 2022 and ICUMT 2023 papers on IoT and cognitive edge nodes",
    "Wireless connectivity measurement": "ICUMT 2023 empirical characterisation of wireless connectivity",
    "Reinforcement learning": "ICCRE 2025 paper on adaptive RL for energy-efficient path planning",
    "Human-robot interaction": "ICCRE 2026 paper on self-supervised intent recognition in human-robot collaboration",
    "Human intent recognition": "ICCRE 2026 paper and TechRxiv 2025 preprint",
    "Franka Emika Panda robot": "PyAIF demonstrated on a Franka Emika Panda arm at the ASL Lab, University of Turku (video)",
    "Smart manufacturing": "TechRxiv 2025 preprint on human intention inference in smart manufacturing",
    "Path planning": "ICCRE 2025 paper on energy-efficient path planning over uneven terrain",
    "Active inference": "ICCRE 2026 paper; PhD research focus",
    "MuJoCo simulation": "Empirically calibrated MuJoCo simulations in his current research on resource-rational robots",
    "Embedded AI": "Current research integrates embedded AI with active inference and adaptive decision making",
    "Hardware characterisation": "Current research includes hardware characterisation of robots and compute (energy/latency)",
    "Energy-aware robotics": "Current research on trading off task performance, computation and energy consumption; RA-L submission on energy-efficient pedestrian awareness",
    "Bounded rationality / resource-rational AI": "Core of his current research and the RA-L, AAMAS and ICRA submissions",
    "Human-robot collaborative assembly": "Collaboration with VTT on a resource-rational planner for a human-robot collaborative assembly cell",
    "Real-world robot experiments": "Physical robot experiments and real-world validation (TurtleBot, Franka Emika Panda)",
    "Scientific writing and publishing":"5 published papers (ICCRE, ICUMT, TechRxiv) and 3 under review (RA-L, AAMAS, ICRA)",
}
# curated neighbours used when a skill has no direct evidence
RELATED = {
    "ROS": ["ROS 2", "TurtleBot (real mobile robot)", "Robot odometry & navigation", "Franka Emika Panda robot"],
    "ROS 2": ["TurtleBot (real mobile robot)", "Robot odometry & navigation", "Franka Emika Panda robot"],
    "Gazebo": ["ROS 2", "TurtleBot (real mobile robot)", "Robot odometry & navigation", "Receding-horizon planning"],
    "SLAM": ["Kalman filtering", "Trilateration / localisation", "Robot odometry & navigation", "Active inference"],
    "C++": ["Numba (JIT acceleration)", "Parallel computing", "Performance regression detection", "NVIDIA GPU telemetry (NVML)"],
    "CUDA": ["Triton GPU kernels", "NVIDIA GPU telemetry (NVML)", "PyTorch", "Benchmarking", "Numba (JIT acceleration)"],
    "ROCm / HIP": ["Triton GPU kernels", "NVIDIA GPU telemetry (NVML)", "Benchmarking", "Performance regression detection"],
    "Multi-node / distributed GPU": ["Slurm (job scheduling)", "Docker", "NVIDIA GPU telemetry (NVML)", "AI operations: incident diagnosis and recovery"],
    "LLM evaluation": ["Agent evaluation", "LLM output grounding and claim auditing", "Benchmarking", "Automated testing"],
    "Kubernetes": ["Docker", "Docker Compose", "Slurm (job scheduling)", "GitHub Actions CI"],
    "MLOps": ["Docker", "GitHub Actions CI", "Python packaging", "Benchmarking", "Automated testing"],
    "Computer vision": ["Kalman filtering", "Value of information", "Image processing (Pillow)", "PyTorch"],
    "LLM fine-tuning": ["Ollama (local LLM serving)", "PyTorch", "LLM tool calling", "Embeddings / semantic search"],
    "Control theory": ["Receding-horizon planning", "Kalman filtering", "Robot odometry & navigation"],
    "Motion planning": ["Path planning", "Receding-horizon planning", "Robot odometry & navigation", "POMDPs"],
    "Embedded systems": ["Bluetooth Low Energy", "IoT / edge devices", "Wireless power transfer"],
    "Web development": ["FastAPI (web APIs)", "Flask (web APIs)", "HTTP clients"],
    "Data engineering": ["pandas", "Python packaging"],
    "TensorFlow": ["PyTorch", "JAX"],
    "Rust": ["Numba (JIT acceleration)", "Python packaging"],
}
DEP_FILES = ("pyproject.toml", "requirements.txt", "requirements-dev.txt", "environment.yml", "setup.cfg")
CODE_EXT = (".py", ".ipynb", ".js", ".ts", ".cpp", ".hpp", ".c", ".h", ".sh", ".ps1", ".toml", ".yml", ".yaml", ".cfg", ".txt", ".md")

def norm_skill_key(s): return re.sub(r"[^a-z0-9+#]+", " ", s.lower()).strip()

def split_md(text, max_len=1100):
    """Split markdown into heading-led sections of bounded size."""
    parts, cur, head = [], [], ""
    for line in text.splitlines():
        if re.match(r"^#{1,4} ", line) and cur:
            parts.append((head, "\n".join(cur))); cur = []
        if re.match(r"^#{1,4} ", line): head = line.lstrip("# ").strip()
        cur.append(line)
    if cur: parts.append((head, "\n".join(cur)))
    out = []
    for h, body in parts:
        body = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", body)              # drop images
        body = re.sub(r"\n{3,}", "\n\n", body).strip()
        while body:
            out.append((h, body[:max_len])); body = body[max_len:]
    return [(h, b) for h, b in out if len(b) > 40]

def py_facts(src):
    try: tree = ast.parse(src)
    except SyntaxError: return None
    imports, defs = set(), []
    for n in ast.walk(tree):
        if isinstance(n, ast.Import): imports.update(a.name.split(".")[0] for a in n.names)
        elif isinstance(n, ast.ImportFrom) and n.module and not n.level: imports.add(n.module.split(".")[0])
    for n in tree.body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and not n.name.startswith("_"):
            defs.append(("class " if isinstance(n, ast.ClassDef) else "def ") + n.name)
    doc = (ast.get_docstring(tree) or "").strip().split("\n\n")[0].replace("\n", " ")
    return {"imports": sorted(imports), "defs": defs[:20], "doc": doc[:240]}

def main():
    profile = json.load(open(os.path.join(ROOT, "knowledge.json"), encoding="utf-8"))
    chunks = [dict(c, kind="profile") for c in profile["chunks"]]
    repos_out, files_out = [], []
    skills = defaultdict(list)

    def add_skill(skill, repo, path, why):
        ev = skills[skill]
        if len(ev) < 8 and not any(e["repo"] == repo and e["path"] == path for e in ev):
            url = f"https://github.com/{USER}/{repo}" + (f"/blob/{branch}/{path}" if path else "")
            ev.append({"repo": repo, "path": path, "why": why, "url": url})

    repos = api(f"/users/{USER}/repos?per_page=100&type=owner")
    for r in sorted(repos, key=lambda r: r["pushed_at"], reverse=True):
        if r["fork"] or r["private"] or r["name"] in SKIP_REPOS: continue
        name, branch = r["name"], r["default_branch"]
        print("repo", name, file=sys.stderr)
        langs = api(f"/repos/{USER}/{name}/languages")
        tar = tarfile.open(fileobj=io.BytesIO(api(f"/repos/{USER}/{name}/tarball/{branch}", raw=True)), mode="r:gz")
        imports_all, deps, paths, readme = Counter(), set(), [], ""
        for m in tar.getmembers():
            if not m.isfile(): continue
            path = m.name.split("/", 1)[1] if "/" in m.name else m.name
            paths.append(path)
            for rx, sk in FILE_SKILLS:
                if re.search(rx, path): add_skill(sk, name, path, f"file {path}")
            if m.size > 400_000 or not path.endswith(CODE_EXT) and os.path.basename(path) not in ("Dockerfile", "Makefile"): continue
            text = tar.extractfile(m).read().decode("utf-8", "replace")
            if path.lower() == "readme.md": readme = text
            if os.path.basename(path) in DEP_FILES:
                for d in re.findall(r'^\s*"?([A-Za-z][A-Za-z0-9_.\-]+)\s*[<>=~!\[";,]', text, re.M):
                    if d.lower() not in {"name", "version", "description", "requires", "readme", "license", "python", "build", "requires-python", "authors", "dependencies", "keywords", "classifiers", "packages", "where", "include", "exclude", "line-length", "target-version", "select", "testpaths", "addopts", "markers", "filterwarnings", "channels"}:
                        deps.add(d)
            entry = {"repo": name, "path": path, "size": m.size}
            if path.endswith(".py"):
                f = py_facts(text)
                if f:
                    entry.update(f)
                    for imp in f["imports"]:
                        imports_all[imp] += 1
                        if imp in IMPORT_SKILLS: add_skill(IMPORT_SKILLS[imp], name, path, f"imports {imp}")
            if path.endswith((".py", ".ipynb", ".js", ".ts", ".cpp", ".c", ".hpp")):
                low = text.lower()
                for rx, sk in TEXT_SKILLS:
                    if re.search(rx, low): add_skill(sk, name, path, f"code mentions {sk.lower()}")
            files_out.append(entry)
        tests = sum(1 for p in paths if re.search(r"(^|/)tests?/.*\.py$", p))
        ci = [p for p in paths if p.startswith(".github/workflows/")]
        summary = (f"Repository {name} ({r.get('description') or 'no description'}). Languages: "
                   + ", ".join(f"{k} {round(100*v/max(1,sum(langs.values())))}%" for k, v in langs.items())
                   + f". {len(paths)} files, {tests} test files" + (", GitHub Actions CI" if ci else "")
                   + (", Dockerfile" if any(p.endswith("Dockerfile") for p in paths) else "")
                   + (". Dependencies: " + ", ".join(sorted(deps)[:30]) if deps else "")
                   + (". Most used imports: " + ", ".join(k for k, _ in imports_all.most_common(18)) if imports_all else "")
                   + f". Last updated {r['pushed_at'][:10]}.")
        url = r["html_url"]
        repos_out.append({"name": name, "url": url, "description": r.get("description") or "", "homepage": r.get("homepage") or "",
                          "languages": langs, "updated": r["pushed_at"][:10], "stars": r["stargazers_count"], "branch": branch,
                          "files": len(paths), "tests": tests, "ci": bool(ci)})
        chunks.append({"id": f"repo:{name}", "kind": "repo", "title": f"{name}: repository overview", "url": url, "text": summary})
        for i, (h, body) in enumerate(split_md(readme)):
            chunks.append({"id": f"readme:{name}:{i}", "kind": "readme", "title": f"{name} README" + (f": {h}" if h else ""), "url": url, "text": body})
    for sk, why in PAPER_SKILLS.items():
        skills[sk].append({"repo": "", "path": "", "why": why, "url": "https://scholar.google.com/citations?user=zKnqMwMAAAAJ&hl=en"})
    pack = {
        "owner": profile.get("owner", USER), "github": USER, "built": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "repos": repos_out, "chunks": chunks, "files": files_out,
        "skills": {k: v for k, v in sorted(skills.items())}, "related": RELATED,
    }
    json.dump(pack, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"wrote {OUT}: {len(repos_out)} repos, {len(chunks)} chunks, {len(files_out)} files, {len(skills)} skills,"
          f" {os.path.getsize(OUT)//1024} KB", file=sys.stderr)

if __name__ == "__main__":
    main()

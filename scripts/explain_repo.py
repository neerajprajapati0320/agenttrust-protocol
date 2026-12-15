#!/usr/bin/env python3
"""AI Repository Explainer (offline, heuristic — no API key needed).

Point it at any local repository and it explains, in simple language:
  1. Project kya karta hai (what the project does)
  2. Kaise run hota hai (how to run it)
  3. Important files kaun-si hain (the files that matter)
  4. Naye developer ko kahan se shuru karna chahiye (where to start)

Usage:
  python scripts/explain_repo.py [path-to-repo] [--lang en|hi]
Defaults to the current directory, English output.
"""

from __future__ import annotations

import ast
import json
import re
import sys
from collections import Counter
from pathlib import Path

SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv",
             "dist", "build", ".pytest_cache", ".idea", ".vscode"}
CODE_EXT = {".py": "Python", ".js": "JavaScript", ".ts": "TypeScript",
            ".tsx": "TypeScript/React", ".jsx": "JavaScript/React",
            ".go": "Go", ".rs": "Rust", ".java": "Java", ".rb": "Ruby",
            ".php": "PHP", ".html": "HTML", ".css": "CSS", ".sh": "Shell"}


def files(root: Path) -> list[Path]:
    out = []
    for p in root.rglob("*"):
        if any(part in SKIP_DIRS for part in p.parts):
            continue
        if p.is_file():
            out.append(p)
    return out


def first_paragraph(readme: Path) -> str:
    if not readme.exists():
        return ""
    lines, para = readme.read_text(errors="ignore").splitlines(), []
    for line in lines:
        s = line.strip()
        if s.startswith(("#", "!", "[!", ">", "|", "```")):
            if para:
                break
            continue
        if s:
            para.append(s)
        elif para:
            break
    return " ".join(para)[:600]


def pyproject_info(root: Path) -> dict:
    p = root / "pyproject.toml"
    if not p.exists():
        return {}
    text = p.read_text(errors="ignore")
    info = {}
    for key in ("name", "description", "requires-python"):
        m = re.search(rf'^{key}\s*=\s*"([^"]+)"', text, re.M)
        if m:
            info[key] = m.group(1)
    deps = re.search(r"^dependencies\s*=\s*\[(.*?)\]", text, re.M | re.S)
    if deps:
        info["dependencies"] = re.findall(r'"([^"]+)"', deps.group(1))
    scripts = re.search(r"\[project\.scripts\](.*?)(?:\n\[|\Z)", text, re.S)
    if scripts:
        info["scripts"] = re.findall(r"^([\w-]+)\s*=", scripts.group(1), re.M)
    return info


def package_json_info(root: Path) -> dict:
    p = root / "package.json"
    if not p.exists():
        return {}
    try:
        d = json.loads(p.read_text(errors="ignore"))
    except json.JSONDecodeError:
        return {}
    return {"name": d.get("name", ""), "description": d.get("description", ""),
            "scripts": list(d.get("scripts", {}).keys())}


def docstring(path: Path) -> str:
    try:
        tree = ast.parse(path.read_text(errors="ignore"))
        doc = ast.get_docstring(tree) or ""
        return doc.strip().splitlines()[0][:110] if doc.strip() else ""
    except (SyntaxError, IndexError):
        return ""


def explain(root: Path, lang: str) -> str:
    all_files = files(root)
    rel = [p.relative_to(root) for p in all_files]
    langs = Counter(CODE_EXT[p.suffix] for p in all_files if p.suffix in CODE_EXT)
    py_info, js_info = pyproject_info(root), package_json_info(root)
    name = py_info.get("name") or js_info.get("name") or root.name
    desc = (py_info.get("description") or js_info.get("description")
            or first_paragraph(root / "README.md"))
    readme_para = first_paragraph(root / "README.md")

    # Important files: entry points, biggest source files, docs, tests.
    entry = [str(r) for r in rel if r.name in
             ("main.py", "app.py", "index.js", "index.ts", "server.py",
              "cli.py", "__main__.py", "manage.py")]
    source = sorted((p for p in all_files if p.suffix in CODE_EXT
                     and "test" not in p.name),
                    key=lambda p: p.stat().st_size, reverse=True)[:6]
    docs = [str(r) for r in rel if r.suffix == ".md"][:8]
    tests = [r for r in rel if "test" in r.name and r.suffix in CODE_EXT]

    run_cmds = []
    if (root / "pyproject.toml").exists() or (root / "requirements.txt").exists():
        run_cmds += ["python -m venv .venv && source .venv/bin/activate",
                     'pip install -e ".[dev]"' if (root / "pyproject.toml").exists()
                     else "pip install -r requirements.txt"]
    if (root / "package.json").exists():
        run_cmds.append("npm install")
        run_cmds += [f"npm run {s}" for s in js_info.get("scripts", [])[:3]]
    if (root / "examples" / "demo.py").exists():
        run_cmds.append("python examples/demo.py   # see it work end to end")
    if (root / "Makefile").exists():
        run_cmds.append("make test   # or: make demo / make api")
    if tests:
        run_cmds.append("pytest   # run the test suite" if langs.get("Python")
                        else "npm test")

    hi = lang == "hi"
    L = []
    L.append(f"# {name} — {'saral bhasha me' if hi else 'explained simply'}\n")
    L.append(f"## 1. {'Project kya karta hai' if hi else 'What this project does'}\n")
    L.append(desc or ("README me description nahi mila." if hi
                      else "No description found in README/metadata."))
    if readme_para and readme_para != desc:
        L.append(f"\n{readme_para}")
    if langs:
        L.append(f"\n**{'Bhashayein' if hi else 'Languages'}:** " +
                 ", ".join(f"{k} ({v} files)" for k, v in langs.most_common(4)) +
                 f" · {len(all_files)} files total")
    deps = py_info.get("dependencies", [])
    if deps:
        L.append(f"**Dependencies:** {', '.join(deps)}")

    L.append(f"\n## 2. {'Kaise run hota hai' if hi else 'How to run it'}\n")
    L.append("```bash\n" + "\n".join(run_cmds or ["# see README"]) + "\n```")

    L.append(f"\n## 3. {'Important files' if hi else 'Important files'}\n")
    if entry:
        L.append(f"- **Entry points:** {', '.join('`'+e+'`' for e in entry)}")
    for p in source:
        d = docstring(p) if p.suffix == ".py" else ""
        L.append(f"- `{p.relative_to(root)}`" + (f" — {d}" if d else ""))
    if docs:
        L.append(f"- **Docs:** {', '.join('`'+d+'`' for d in docs)}")
    if tests:
        L.append(f"- **Tests:** {len(tests)} test files")

    L.append(f"\n## 4. {'Naye developer kahan se shuru kare' if hi else 'Where a new developer should start'}\n")
    steps = []
    if (root / "README.md").exists():
        steps.append("README.md padho — overview aur quickstart wahi hai."
                     if hi else "Read README.md — overview and quickstart live there.")
    if (root / "examples").exists():
        steps.append("examples/ chalao — project ko kaam karte dekho, phir code padho."
                     if hi else "Run examples/ — watch it work before reading code.")
    if source:
        steps.append(f"`{source[0].relative_to(root)}` se code padhna shuru karo — sabse bada/core module hai."
                     if hi else f"Start reading code at `{source[0].relative_to(root)}` — the core module.")
    if tests:
        steps.append("Tests chalao aur ek test padho — behaviour sabse saaf wahi samajh aata hai."
                     if hi else "Run the tests and read one — behaviour is clearest there.")
    if (root / "CONTRIBUTING.md").exists():
        steps.append("CONTRIBUTING.md dekho — contribution ke rules wahi hain."
                     if hi else "Check CONTRIBUTING.md before your first PR.")
    L += [f"{i}. {s}" for i, s in enumerate(steps, 1)]
    return "\n".join(L) + "\n"


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    lang = "hi" if "--lang" in sys.argv and "hi" in sys.argv else "en"
    root = Path(args[0]).resolve() if args else Path.cwd()
    if not root.is_dir():
        print(f"not a directory: {root}", file=sys.stderr)
        return 2
    print(explain(root, lang))
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Auto-documentation + call graph + tech-stack detection.

Generates from the source itself (AST, no imports executed):
  docs/API_REFERENCE.md  - every public class/function with its docstring
  docs/CALL_GRAPH.md     - module dependency/call graph (Mermaid)
  docs/STACK.md          - detected technology stack

Usage:  python scripts/generate_code_docs.py
"""

from __future__ import annotations

import ast
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "agenttrust"


def modules() -> list[Path]:
    return sorted(PKG.glob("*.py"))


def api_reference() -> str:
    lines = ["# API Reference (auto-generated)",
             "",
             "Generated from docstrings by `scripts/generate_code_docs.py`.",
             "For the REST API see [API.md](API.md).", ""]
    for path in modules():
        tree = ast.parse(path.read_text(errors="ignore"))
        lines.append(f"## `agenttrust/{path.name}`")
        doc = ast.get_docstring(tree)
        if doc:
            lines.append(f"\n{doc.strip()}\n")
        for node in tree.body:
            if isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
                d = (ast.get_docstring(node) or "").strip().splitlines()
                lines.append(f"### class `{node.name}`"
                             + (f" — {d[0]}" if d else ""))
                for item in node.body:
                    if isinstance(item, ast.FunctionDef) \
                            and not item.name.startswith("_"):
                        args = ", ".join(a.arg for a in item.args.args
                                         if a.arg != "self")
                        dd = (ast.get_docstring(item) or "").strip().splitlines()
                        lines.append(f"- `{item.name}({args})`"
                                     + (f" — {dd[0]}" if dd else ""))
            elif isinstance(node, ast.FunctionDef) \
                    and not node.name.startswith("_"):
                args = ", ".join(a.arg for a in node.args.args)
                d = (ast.get_docstring(node) or "").strip().splitlines()
                lines.append(f"- `{node.name}({args})`"
                             + (f" — {d[0]}" if d else ""))
        lines.append("")
    return "\n".join(lines)


def call_graph() -> str:
    edges = set()
    for path in modules():
        src = path.stem
        tree = ast.parse(path.read_text(errors="ignore"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.level == 1 and node.module:
                edges.add((src, node.module.split(".")[0]))
    lines = ["# Call / Dependency Graph (auto-generated)", "",
             "Which module depends on which, from relative imports.",
             "Arrows point from caller to the module it uses.", "",
             "```mermaid", "flowchart LR"]
    for a, b in sorted(edges):
        if a != b:
            lines.append(f"    {a} --> {b}")
    lines += ["```", "",
              "Reading guide: `sdk`, `api` and `mcp_server` are the three "
              "interfaces; all of them call `service`, which orchestrates "
              "`mandate`, `recorder`, `ledger`, `verifier`, `dispute` and "
              "`rails`. Leaf modules (`canonical`, `errors`, `states`) "
              "depend on nothing else in the package.", ""]
    return "\n".join(lines)


def stack() -> str:
    exts = Counter()
    for p in ROOT.rglob("*"):
        if p.is_file() and ".git" not in p.parts:
            exts[p.suffix] += 1
    pyproject = (ROOT / "pyproject.toml").read_text(errors="ignore")
    deps = re.findall(r'"([a-zA-Z0-9_-]+)>=', pyproject)
    lines = ["# Technology Stack (auto-detected)", "",
             "| Layer | Technology |", "| --- | --- |",
             "| Language | Python >= 3.10 |",
             "| REST API | FastAPI + Uvicorn |",
             "| Agent interface | MCP over stdio JSON-RPC |",
             "| Crypto | Ed25519 via `cryptography` |",
             "| Database | SQLite (simulated ledger); in-memory deals |",
             "| Verification | pytest acceptance bundles (subprocess) |",
             "| Tests / CI | pytest, GitHub Actions (CI + Security Scan) |",
             "| Packaging | pyproject.toml, Dockerfile, devcontainer |",
             "", f"Runtime dependencies: {', '.join(deps)}.",
             "", "File types in repo: " +
             ", ".join(f"{k or '(none)'} ×{v}" for k, v in exts.most_common(8)),
             ""]
    return "\n".join(lines)


def main() -> int:
    (ROOT / "docs/API_REFERENCE.md").write_text(api_reference())
    (ROOT / "docs/CALL_GRAPH.md").write_text(call_graph())
    (ROOT / "docs/STACK.md").write_text(stack())
    print("wrote docs/API_REFERENCE.md, docs/CALL_GRAPH.md, docs/STACK.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())

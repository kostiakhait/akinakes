# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

"""Agent module utilities: manifest parsing, AST contract extraction, zip pack/unpack."""
from __future__ import annotations

import ast
import importlib.util
import inspect
import io
import zipfile
from pathlib import Path
from typing import Any

try:
    import tomllib  # Python 3.11+
except ImportError:  # pragma: no cover
    try:
        import tomli as tomllib  # type: ignore
    except ImportError:
        tomllib = None  # type: ignore

try:
    import tomli_w  # for writing TOML
except ImportError:
    tomli_w = None  # type: ignore


# ── Manifest ──────────────────────────────────────────────────────────────────

def parse_manifest(module_dir: str | Path) -> dict[str, Any]:
    """Read and parse agent.toml from *module_dir*.  Returns raw dict."""
    path = Path(module_dir) / "agent.toml"
    if not path.exists():
        raise FileNotFoundError(f"agent.toml not found in {module_dir}")
    raw = path.read_bytes()
    if tomllib is None:
        raise RuntimeError("tomllib / tomli not available — install tomli")
    return tomllib.loads(raw.decode())


def validate_manifest(manifest: dict[str, Any]) -> list[str]:
    """Return list of validation errors (empty = valid)."""
    errors: list[str] = []
    agent = manifest.get("agent", {})
    for field in ("uid", "role", "entry_point", "description"):
        if not agent.get(field):
            errors.append(f"[agent].{field} is required")
    files = manifest.get("files", [])
    for i, f in enumerate(files):
        if not f.get("path"):
            errors.append(f"files[{i}].path is required")
        if not f.get("purpose"):
            errors.append(f"files[{i}].purpose is required")
    return errors


# ── AST contract extraction ───────────────────────────────────────────────────

def extract_contract(filepath: str | Path) -> str:
    """Extract module docstring + all public function/class signatures and docstrings.

    Returns a compact text block suitable for embedding in agent.toml [[files]] contract.
    """
    source = Path(filepath).read_text(encoding="utf-8")
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        return f"(syntax error: {exc})"

    lines: list[str] = []

    # Module docstring
    mod_doc = ast.get_docstring(tree)
    if mod_doc:
        lines.append(f'"""{mod_doc}"""')
        lines.append("")

    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        # Skip private names
        if node.name.startswith("_"):
            continue
        # Skip nested (only top-level)
        if not isinstance(node, ast.ClassDef):
            parent_classes = [
                n for n in ast.walk(tree)
                if isinstance(n, ast.ClassDef) and node in ast.walk(n)
            ]
            if parent_classes:
                continue

        sig = _build_signature(node, source)
        doc = ast.get_docstring(node)
        lines.append(sig)
        if doc:
            # Indent docstring under signature
            for dl in doc.splitlines():
                lines.append(f"    {dl}")
        lines.append("")

    return "\n".join(lines).rstrip()


def _build_signature(node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef,
                     source: str) -> str:
    """Reconstruct a one-line signature from the AST node."""
    if isinstance(node, ast.ClassDef):
        bases = ", ".join(ast.unparse(b) for b in node.bases) if node.bases else ""
        return f"class {node.name}({bases}):" if bases else f"class {node.name}:"

    prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
    args = ast.unparse(node.args)
    ret = f" -> {ast.unparse(node.returns)}" if node.returns else ""
    return f"{prefix} {node.name}({args}){ret}"


# ── Manifest contract update ──────────────────────────────────────────────────

def update_manifest_contracts(module_dir: str | Path) -> None:
    """Re-extract contracts from all .py files and rewrite [[files]] in agent.toml."""
    module_dir = Path(module_dir)
    manifest = parse_manifest(module_dir)

    files_list: list[dict] = manifest.get("files", [])
    for entry in files_list:
        py_path = module_dir / entry["path"]
        if py_path.exists() and py_path.suffix == ".py":
            entry["contract"] = extract_contract(py_path)

    _write_manifest(module_dir, manifest)


def _write_manifest(module_dir: Path, manifest: dict[str, Any]) -> None:
    """Serialise manifest back to agent.toml (TOML format)."""
    path = module_dir / "agent.toml"
    if tomli_w is not None:
        path.write_bytes(tomli_w.dumps(manifest).encode())
        return
    # Fallback: manual minimal TOML serialiser for the subset we use
    path.write_text(_to_toml(manifest), encoding="utf-8")


def _to_toml(d: dict, indent: int = 0) -> str:
    """Minimal TOML serialiser (supports str/int/float/bool/list/dict/[[array]])."""
    lines: list[str] = []
    pad = "  " * indent

    for k, v in d.items():
        if k == "files" and isinstance(v, list):
            # TOML array of tables
            for item in v:
                lines.append(f"[[files]]")
                for ik, iv in item.items():
                    lines.append(f"{_toml_val(ik, iv)}")
                lines.append("")
        elif isinstance(v, dict):
            lines.append(f"[{k}]")
            for dk, dv in v.items():
                lines.append(_toml_val(dk, dv))
            lines.append("")
        else:
            lines.append(_toml_val(k, v))

    return "\n".join(lines)


def _toml_val(k: str, v: Any) -> str:
    if isinstance(v, bool):
        return f"{k} = {'true' if v else 'false'}"
    if isinstance(v, (int, float)):
        return f"{k} = {v}"
    if isinstance(v, str):
        escaped = v.replace('\\', '\\\\').replace('"', '\\"')
        if "\n" in v:
            return f'{k} = """\n{v}\n"""'
        return f'{k} = "{escaped}"'
    if isinstance(v, list):
        items = ", ".join(_toml_scalar(i) for i in v)
        return f"{k} = [{items}]"
    return f"{k} = {v!r}"


def _toml_scalar(v: Any) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, str):
        return f'"{v}"'
    return str(v)


# ── Pack / Unpack ─────────────────────────────────────────────────────────────

def pack_module(module_dir: str | Path) -> bytes:
    """Zip the module directory.  All files are stored relative to *module_dir*."""
    module_dir = Path(module_dir)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(module_dir.rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts:
                zf.write(p, p.relative_to(module_dir))
    return buf.getvalue()


def unpack_module(zip_bytes: bytes, dest_dir: str | Path) -> None:
    """Extract zip into *dest_dir* (created if absent)."""
    dest_dir = Path(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        zf.extractall(dest_dir)

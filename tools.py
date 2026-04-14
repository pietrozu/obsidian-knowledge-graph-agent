"""
tools.py — ferramentas do agente para navegar o vault Obsidian.

Modo de operação:
  [CLI]      Usa obsidian-cli (npm/Node.js) — requer instalação separada.
             Habilitado automaticamente quando o executável está no PATH.
  [fallback] Leitura direta de arquivos .md via Python puro.
             Ativo sempre que o CLI não estiver disponível.

Status atual: CLI não disponível → todas as operações usam [fallback].
"""

import re
import subprocess
from pathlib import Path

from config import OBSIDIAN_CLI_AVAILABLE, VAULT_PATH

_VAULT = Path(VAULT_PATH)

# ---------------------------------------------------------------------------
# Helpers internos
# ---------------------------------------------------------------------------

def _log(mode: str, fn: str, detail: str = "") -> None:
    suffix = f" — {detail}" if detail else ""
    print(f"[{mode}]  {fn}{suffix}")


def _parse_frontmatter(text: str) -> dict:
    """Extrai o bloco YAML do frontmatter de uma nota Obsidian."""
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    if end == -1:
        return {}
    block = text[4:end]
    result = {}
    for line in block.splitlines():
        if ":" in line:
            k, _, v = line.partition(":")
            result[k.strip()] = v.strip()
    return result


def _frontmatter_tags(fm: dict) -> list[str]:
    """Retorna lista de tags do frontmatter (suporta 'tags: [a, b]' e 'tags: a')."""
    raw = fm.get("tags", "")
    raw = raw.strip("[]")
    return [t.strip() for t in raw.split(",") if t.strip()]


def _all_md_files() -> list[Path]:
    return list(_VAULT.rglob("*.md"))


# ---------------------------------------------------------------------------
# obsidian_search
# ---------------------------------------------------------------------------

def obsidian_search(query: str, tags: list[str] | None = None) -> str:
    """
    Busca notas no vault que contenham o texto da query e,
    opcionalmente, todas as tags especificadas.
    Retorna lista formatada com caminho relativo e trecho relevante.
    """
    if OBSIDIAN_CLI_AVAILABLE:
        _log("CLI", "obsidian_search", query)
        args = ["obsidian-cli", "search", "--vault", VAULT_PATH, "--query", query]
        if tags:
            for tag in tags:
                args += ["--tag", tag]
        result = subprocess.run(args, capture_output=True, text=True, encoding="utf-8")
        if result.returncode == 0:
            return result.stdout.strip()

    _log("fallback", "obsidian_search", query)
    query_lower = query.lower()
    matches = []

    for md in _all_md_files():
        try:
            text = md.read_text(encoding="utf-8")
        except Exception:
            continue

        if query_lower not in text.lower():
            continue

        if tags:
            fm = _parse_frontmatter(text)
            note_tags = _frontmatter_tags(fm)
            if not all(t in note_tags for t in tags):
                continue

        # Extrai trecho ao redor da primeira ocorrência
        idx = text.lower().find(query_lower)
        start = max(0, idx - 80)
        end = min(len(text), idx + 160)
        snippet = text[start:end].replace("\n", " ").strip()
        rel = md.relative_to(_VAULT)
        matches.append(f"- {rel}\n  …{snippet}…")

    if not matches:
        return f"Nenhuma nota encontrada para: '{query}'"
    return f"Encontradas {len(matches)} nota(s):\n" + "\n".join(matches)


# ---------------------------------------------------------------------------
# obsidian_read
# ---------------------------------------------------------------------------

def obsidian_read(path: str) -> str:
    """Lê o conteúdo completo de uma nota pelo caminho relativo no vault."""
    if OBSIDIAN_CLI_AVAILABLE:
        _log("CLI", "obsidian_read", path)
        result = subprocess.run(
            ["obsidian-cli", "read", "--vault", VAULT_PATH, "--path", path],
            capture_output=True, text=True, encoding="utf-8",
        )
        if result.returncode == 0:
            return result.stdout.strip()

    _log("fallback", "obsidian_read", path)
    target = _VAULT / path
    if not target.exists():
        # Tenta busca case-insensitive
        name = Path(path).name.lower()
        candidates = [f for f in _all_md_files() if f.name.lower() == name]
        if candidates:
            target = candidates[0]
        else:
            return f"Nota não encontrada: {path}"
    return target.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# obsidian_list_tags
# ---------------------------------------------------------------------------

def obsidian_list_tags() -> str:
    """Lista todas as tags presentes no vault com contagem de ocorrências."""
    if OBSIDIAN_CLI_AVAILABLE:
        _log("CLI", "obsidian_list_tags")
        result = subprocess.run(
            ["obsidian-cli", "tags", "--vault", VAULT_PATH],
            capture_output=True, text=True, encoding="utf-8",
        )
        if result.returncode == 0:
            return result.stdout.strip()

    _log("fallback", "obsidian_list_tags")
    tag_count: dict[str, int] = {}

    for md in _all_md_files():
        try:
            text = md.read_text(encoding="utf-8")
        except Exception:
            continue
        fm = _parse_frontmatter(text)
        for tag in _frontmatter_tags(fm):
            tag_count[tag] = tag_count.get(tag, 0) + 1

    if not tag_count:
        return "Nenhuma tag encontrada no vault."
    lines = sorted(tag_count.items(), key=lambda x: -x[1])
    return "Tags no vault:\n" + "\n".join(f"  #{tag} ({count})" for tag, count in lines)


# ---------------------------------------------------------------------------
# obsidian_list_notes
# ---------------------------------------------------------------------------

def obsidian_list_notes(folder: str) -> str:
    """Lista todas as notas dentro de uma pasta do vault."""
    if OBSIDIAN_CLI_AVAILABLE:
        _log("CLI", "obsidian_list_notes", folder)
        result = subprocess.run(
            ["obsidian-cli", "list", "--vault", VAULT_PATH, "--folder", folder],
            capture_output=True, text=True, encoding="utf-8",
        )
        if result.returncode == 0:
            return result.stdout.strip()

    _log("fallback", "obsidian_list_notes", folder)
    target_dir = _VAULT / folder
    if not target_dir.exists():
        return f"Pasta não encontrada no vault: {folder}"

    files = sorted(target_dir.rglob("*.md"))
    if not files:
        return f"Nenhuma nota encontrada em: {folder}"
    lines = [str(f.relative_to(_VAULT)) for f in files]
    return f"{len(lines)} nota(s) em '{folder}':\n" + "\n".join(f"  - {l}" for l in lines)


# ---------------------------------------------------------------------------
# obsidian_list_vault
# ---------------------------------------------------------------------------

def obsidian_list_vault() -> str:
    """
    Lista todas as pastas de primeiro nível do vault e as notas dentro de cada uma.
    Usado para descobrir a estrutura real antes de qualquer operação.
    """
    _log("fallback", "obsidian_list_vault")

    top_dirs = sorted(
        d for d in _VAULT.iterdir()
        if d.is_dir() and not d.name.startswith(".")
    )
    root_notes = sorted(_VAULT.glob("*.md"))

    lines: list[str] = ["Estrutura atual do vault:"]

    if root_notes:
        lines.append("  (raiz)/")
        for f in root_notes:
            lines.append(f"    - {f.name}")

    for d in top_dirs:
        notes = sorted(d.rglob("*.md"))
        lines.append(f"  {d.name}/  ({len(notes)} nota(s))")
        for f in notes:
            lines.append(f"    - {f.relative_to(_VAULT)}")

    if not top_dirs and not root_notes:
        lines.append("  (vault vazio)")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# obsidian_write
# ---------------------------------------------------------------------------

def obsidian_write(path: str, content: str) -> str:
    """
    Cria ou sobrescreve uma nota no vault.
    Sempre usa escrita direta — o CLI não oferece essa operação.
    Retorna o caminho absoluto do arquivo criado.
    """
    _log("fallback", "obsidian_write", path)
    abs_path = _VAULT / path
    abs_path.parent.mkdir(parents=True, exist_ok=True)
    abs_path.write_text(content, encoding="utf-8")
    return str(abs_path)


# ---------------------------------------------------------------------------
# Dispatcher
# ---------------------------------------------------------------------------

TOOL_HANDLERS: dict[str, callable] = {
    "obsidian_search":      lambda inp: obsidian_search(inp["query"], inp.get("tags")),
    "obsidian_read":        lambda inp: obsidian_read(inp["path"]),
    "obsidian_list_tags":   lambda inp: obsidian_list_tags(),
    "obsidian_list_notes":  lambda inp: obsidian_list_notes(inp["folder"]),
    "obsidian_list_vault":  lambda inp: obsidian_list_vault(),
    "obsidian_write":       lambda inp: obsidian_write(inp["path"], inp["content"]),
}

#!/usr/bin/env python3
"""
Agente de síntese do vault Obsidian — Localiza Labs

Uso:
  python agent.py "que padrões existem entre entrevistas de clientes e decisões de roadmap?"
  python agent.py "quais são os riscos da migração do ERP legado?" --mock
"""

import argparse
import json
import os
import re
import sys
from datetime import date
from pathlib import Path

# Garante saída UTF-8 no terminal do Windows
if sys.stdout.encoding != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8")
if sys.stderr.encoding != "utf-8":
    sys.stderr.reconfigure(encoding="utf-8")

from config import ANTHROPIC_MODEL, INSIGHTS_DIR, VAULT_PATH
from tools import TOOL_HANDLERS

# ---------------------------------------------------------------------------
# Schemas das ferramentas
# ---------------------------------------------------------------------------

TOOLS_SCHEMA = [
    {
        "name": "obsidian_search",
        "description": (
            "Busca notas no vault Obsidian por texto livre e, opcionalmente, por tags. "
            "Retorna lista de notas com título, caminho e trecho relevante. "
            "Faça múltiplas buscas com variações de termos para cobrir bem o tema."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Texto ou expressão a buscar nas notas.",
                },
                "tags": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Tags opcionais para filtrar (ex: ['discovery', 'multas']).",
                },
            },
            "required": ["query"],
        },
    },
    {
        "name": "obsidian_read",
        "description": (
            "Lê o conteúdo completo de uma nota pelo caminho relativo no vault. "
            "Use após obsidian_search para aprofundar nas notas mais relevantes."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Caminho relativo da nota (ex: 'discovery/entrevista-cliente-abc.md').",
                }
            },
            "required": ["path"],
        },
    },
    {
        "name": "obsidian_list_tags",
        "description": "Lista todas as tags existentes no vault — útil para entender a taxonomia antes de buscar.",
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
    {
        "name": "obsidian_list_notes",
        "description": "Lista todas as notas dentro de uma pasta específica do vault.",
        "input_schema": {
            "type": "object",
            "properties": {
                "folder": {
                    "type": "string",
                    "description": "Nome da pasta relativa ao vault (ex: 'discovery', 'decisoes', 'entrevistas').",
                }
            },
            "required": ["folder"],
        },
    },
    {
        "name": "obsidian_list_vault",
        "description": (
            "Lista todas as pastas de primeiro nível do vault e as notas dentro de cada uma. "
            "Use sempre que precisar redescobrir a estrutura atual do vault durante a conversa."
        ),
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
    {
        "name": "obsidian_write",
        "description": (
            "Cria ou sobrescreve uma nota no vault. "
            "Use para salvar o insight final como uma nota Markdown no Obsidian."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Caminho relativo dentro do vault onde salvar (ex: 'insights/2026-04-07-roadmap.md').",
                },
                "content": {
                    "type": "string",
                    "description": "Conteúdo Markdown completo da nota a salvar.",
                },
            },
            "required": ["path", "content"],
        },
    },
]

# ---------------------------------------------------------------------------
# Mock
# ---------------------------------------------------------------------------

MOCK_INSIGHT = """\
---
tags: [insight, discovery, roadmap]
pergunta: "mock: padrões entre entrevistas e roadmap"
data: {date}
---

# Padrões entre entrevistas de clientes e decisões de roadmap

## Contexto

Análise mockada para fins de teste. O vault contém notas de discovery nas pastas
`entrevistas/` e `decisoes/`, além de itens de roadmap em `roadmap/`.

## Síntese

As entrevistas com clientes B2B ([[entrevista-cliente-abc]], [[entrevista-cliente-xyz]])
mostram recorrência de dor relacionada a **alertas duplicados de manutenção** — tema que
aparece diretamente em [[decisao-servico-status-veiculo]], onde a decisão de criar um
serviço centralizado de status foi registrada mas ainda não priorizada no roadmap.

O domínio de **multas** aparece em 3 entrevistas como fonte de atrito, mas nenhuma
decisão de roadmap referencia explicitamente essas entrevistas, indicando uma lacuna
de rastreabilidade entre discovery e execução.

## Padrões identificados

- Feedbacks de clientes raramente são linkados a decisões de produto no vault.
- Domínio de manutenção concentra o maior volume de dor relatada (60% das entrevistas).
- Decisões de migração de legado não citam impacto em SLA para o cliente final.

## Sugestões de novos links

- [[entrevista-cliente-abc]] → [[decisao-servico-status-veiculo]]: dor relatada originou a decisão
- [[entrevista-cliente-xyz]] → [[multas/fluxo-contestacao]]: cliente mencionou o fluxo diretamente
- [[roadmap-q2]] → [[entrevista-cliente-abc]]: rastreabilidade de origem do item

## Próximas perguntas sugeridas

- Quais decisões de roadmap ainda não têm nenhuma entrevista como origem?
- Qual é o impacto da migração do ERP legado no SLA percebido pelo cliente?

---
*Gerado por agente Claude em {date} (modo mock). Revise antes de usar como referência.*
"""

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _load_system_prompt() -> str:
    path = Path(__file__).parent / "agent_system_prompt.md"
    return path.read_text(encoding="utf-8")


def _insight_path(question: str, folder: str | None = None) -> str:
    """Gera o caminho da nota de insight dentro do vault."""
    today = date.today().isoformat()
    slug = (
        question.lower()
        .replace("?", "").replace("!", "").replace(",", "")
        .replace("  ", " ").strip()
        .replace(" ", "-")[:50]
    )
    base = folder.strip("/") if folder else INSIGHTS_DIR
    return f"{base}/{today}-{slug}.md"


def _vault_scan() -> str:
    """Descobre a estrutura atual do vault e retorna como string de contexto."""
    from tools import obsidian_list_vault
    print("[agent] Vault scan — descobrindo estrutura atual...", file=sys.stderr)
    structure = obsidian_list_vault()
    print(f"[agent] Vault scan concluído.", file=sys.stderr)
    return structure


def _run_prompt_mode(question: str) -> None:
    """
    Modo sem API key: busca notas relevantes no vault e monta um prompt
    estruturado para ser colado no Claude Code.
    """
    from tools import obsidian_search, obsidian_list_tags, obsidian_read, obsidian_list_notes

    print("[prompt] Coletando contexto do vault...", file=sys.stderr)

    # 0. Vault scan: descobre estrutura real antes de qualquer busca
    vault_structure = _vault_scan()

    # 1. Tags disponíveis
    tags_result = obsidian_list_tags()

    # 2. Buscas: pergunta completa + termos extraídos
    search_results: dict[str, str] = {}
    terms = [question]
    # Extrai sub-termos separados por vírgula, "e", "ou"
    for part in re.split(r"[,;]| e | ou ", question):
        part = part.strip()
        if len(part) > 6:
            terms.append(part)

    seen_notes: set[str] = set()
    for term in terms[:4]:  # máx 4 buscas
        result = obsidian_search(term)
        search_results[term] = result

    # 3. Coleta caminhos únicos encontrados nas buscas
    note_paths: list[str] = []
    for result in search_results.values():
        for line in result.splitlines():
            line = line.strip()
            if line.startswith("-") and line.endswith(".md"):
                path = line.lstrip("- ").strip()
                # Normaliza separadores
                path = path.replace("\\", "/")
                if path not in seen_notes:
                    seen_notes.add(path)
                    note_paths.append(path)

    # 4. Lê conteúdo das notas (máx 8 para não estourar o contexto)
    notes_content: list[tuple[str, str]] = []
    for path in note_paths[:8]:
        content = obsidian_read(path)
        if not content.startswith("Nota não encontrada"):
            notes_content.append((path, content))
            print(f"[prompt]   lida: {path}", file=sys.stderr)

    system_prompt = _load_system_prompt()
    today = date.today().isoformat()
    insight_path = _insight_path(question)

    # 5. Monta o prompt
    sep = "=" * 70
    lines: list[str] = [
        sep,
        "PROMPT PARA CLAUDE CODE — COLE ABAIXO DESTA LINHA",
        sep,
        "",
        "## Contexto do sistema",
        "",
        system_prompt,
        "",
        sep,
        "",
        "## Estrutura atual do vault (vault scan)",
        "",
        vault_structure,
        "",
        sep,
        "",
        f"## Tags existentes no vault",
        "",
        tags_result,
        "",
        sep,
        "",
        f"## Buscas realizadas no vault ({len(search_results)} termo(s))",
        "",
    ]
    for term, result in search_results.items():
        lines += [f"### Busca: {term!r}", "", result, ""]

    lines += [sep, "", f"## Conteúdo das notas relevantes ({len(notes_content)} nota(s) lidas)", ""]
    if notes_content:
        for path, content in notes_content:
            lines += [f"### {path}", "", content, ""]
    else:
        lines += ["*Nenhuma nota encontrada para os termos buscados.*", ""]

    lines += [
        sep,
        "",
        "## Pergunta",
        "",
        question,
        "",
        "## Instrução",
        "",
        f"Analise as notas do vault acima e responda à pergunta.",
        f"Ao final da sua resposta, inclua o bloco markdown completo da nota de insight",
        f"que devo salvar em `{insight_path}` — seguindo o formato definido no contexto do sistema.",
        f"Hoje é {today}.",
        "",
        sep,
    ]

    print("\n" + "\n".join(lines))
    print(
        f"\n[prompt] Pronto. Copie tudo acima (entre os separadores) e cole no Claude Code.",
        file=sys.stderr,
    )
    print(
        f"[prompt] Depois rode:  python agent.py --save {insight_path}",
        file=sys.stderr,
    )


def _run_save_mode(vault_path_arg: str) -> None:
    """
    Lê resposta do stdin (ou interativamente) e salva como nota no vault.
    Uso: python agent.py --save insights/2026-04-07-slug.md
    Cole o bloco markdown e finalize com Ctrl+Z (Windows) ou Ctrl+D (Unix).
    """
    from tools import obsidian_write

    if sys.stdin.isatty():
        print(f"Cole o conteúdo Markdown da nota e finalize com Ctrl+Z (Enter) no Windows:")
    content = sys.stdin.read()
    if not content.strip():
        sys.exit("Erro: nenhum conteúdo recebido no stdin.")

    abs_path = obsidian_write(vault_path_arg, content)
    print(f"\n[save] Nota salva: {abs_path}")


def _run_loop(question: str, folder: str | None = None, no_save: bool = False) -> str:
    """Executa o agentic loop e retorna o caminho da nota salva no vault."""
    import anthropic

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        sys.exit("Erro: variável de ambiente ANTHROPIC_API_KEY não definida.")

    client = anthropic.Anthropic(api_key=api_key)
    system_prompt = _load_system_prompt()
    insight_path = _insight_path(question, folder)

    # Vault scan: descobre estrutura real antes de enviar qualquer mensagem ao modelo
    vault_structure = _vault_scan()
    vault_context = (
        f"## Estrutura atual do vault\n\n{vault_structure}\n\n"
        f"Use esta estrutura para decidir onde buscar e onde salvar. "
        f"Nunca assuma que uma pasta existe sem verificar acima.\n\n"
        f"---\n\n"
    )

    if no_save:
        user_message = (
            vault_context
            + f'Pergunta: "{question}"\n\n'
            f"Sintetize a resposta e apresente o conteúdo completo da nota de insight "
            f"em Markdown (no formato definido no system prompt), mas NÃO use obsidian_write — "
            f"apenas exiba o resultado no bloco final da sua resposta."
        )
    else:
        user_message = (
            vault_context
            + f'Pergunta: "{question}"\n\n'
            f"Após sintetizar a resposta, salve o insight como nota Obsidian usando "
            f'obsidian_write com path="{insight_path}".'
        )

    messages = [{"role": "user", "content": user_message}]
    saved_path: str | None = None
    iteration = 0

    print(f"[agent] Pergunta: {question!r}")
    if no_save:
        print(f"[agent] Modo --no-save: resultado será impresso no terminal.")
    else:
        print(f"[agent] A nota será salva em: {VAULT_PATH}/{insight_path}")

    while True:
        iteration += 1
        print(f"[agent] Iteração {iteration} — chamando {ANTHROPIC_MODEL}...")

        response = client.messages.create(
            model=ANTHROPIC_MODEL,
            max_tokens=8192,
            system=system_prompt,
            tools=TOOLS_SCHEMA,
            messages=messages,
        )

        print(f"[agent] stop_reason={response.stop_reason}  blocos={len(response.content)}")
        messages.append({"role": "assistant", "content": response.content})

        if response.stop_reason == "end_turn":
            # Em modo --no-save, imprime o texto da resposta final no terminal
            if no_save:
                for block in response.content:
                    if hasattr(block, "text"):
                        print(f"\n{'=' * 70}")
                        print("RESULTADO (--no-save)")
                        print(f"{'=' * 70}\n")
                        print(block.text)
                        print(f"\n{'=' * 70}")
            return saved_path or insight_path

        if response.stop_reason == "tool_use":
            tool_results = []
            for block in response.content:
                if block.type != "tool_use":
                    continue

                tool_name  = block.name
                tool_input = block.input
                print(f"[tool]  {tool_name}({json.dumps(tool_input, ensure_ascii=False)[:120]})")

                handler = TOOL_HANDLERS.get(tool_name)
                if handler is None:
                    result_content = f"Erro: ferramenta '{tool_name}' não encontrada."
                    is_error = True
                else:
                    try:
                        if tool_name == "obsidian_write" and no_save:
                            # Imprime o conteúdo em vez de salvar
                            note_content = tool_input.get("content", "")
                            note_path = tool_input.get("path", insight_path)
                            print(f"\n{'=' * 70}")
                            print(f"RESULTADO (--no-save) — seria salvo em: {note_path}")
                            print(f"{'=' * 70}\n")
                            print(note_content)
                            print(f"\n{'=' * 70}")
                            result_content = f"[no-save] Nota exibida no terminal (não salva): {note_path}"
                            is_error = False
                        else:
                            result_content = handler(tool_input)
                            is_error = False
                        # Registra o caminho quando obsidian_write é chamado
                        if tool_name == "obsidian_write" and not no_save:
                            saved_path = result_content
                        # Trunca outputs grandes para não estourar o contexto
                        if len(result_content) > 8000:
                            result_content = result_content[:8000] + "\n...[truncado]"
                    except Exception as exc:
                        result_content = f"Erro ao executar {tool_name}: {exc}"
                        is_error = True

                status = "ERRO" if is_error else "ok"
                print(f"[tool]  ↳ {status} ({len(result_content)} chars)")

                tool_results.append({
                    "type":        "tool_result",
                    "tool_use_id": block.id,
                    "content":     result_content,
                    "is_error":    is_error,
                })

            messages.append({"role": "user", "content": tool_results})
            continue

        raise RuntimeError(f"stop_reason inesperado: {response.stop_reason}")


# ---------------------------------------------------------------------------
# Entrypoint
# ---------------------------------------------------------------------------


def main():
    parser = argparse.ArgumentParser(
        description="Agente de síntese do vault Obsidian — Localiza Labs",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Exemplos:\n"
            '  python agent.py "quais são os riscos da migração do ERP?" --mock\n'
            '  python agent.py "flavors BV e segmentação de SKUs" --prompt\n'
            '  python agent.py "flavors BV" --folder plataforma/arquitetura\n'
            '  python agent.py "flavors BV" --no-save\n'
            '  python agent.py --save insights/2026-04-07-flavors-bv.md'
        ),
    )
    parser.add_argument(
        "question",
        nargs="?",
        help="Pergunta em linguagem natural sobre o vault",
    )
    parser.add_argument(
        "--mock",
        action="store_true",
        help="Usa resposta mockada sem chamar a API (para testes)",
    )
    parser.add_argument(
        "--prompt",
        action="store_true",
        help="Busca notas e imprime prompt pronto para colar no Claude Code (sem API key)",
    )
    parser.add_argument(
        "--save",
        metavar="VAULT_PATH",
        help="Lê resposta do stdin e salva como nota no vault (ex: insights/2026-04-07-slug.md)",
    )
    parser.add_argument(
        "--folder",
        metavar="PASTA",
        help="Salva a nota nesta pasta do vault em vez de insights/ (ex: plataforma/arquitetura)",
    )
    parser.add_argument(
        "--no-save",
        action="store_true",
        dest="no_save",
        help="Executa o agente e imprime o resultado no terminal sem salvar no vault",
    )
    args = parser.parse_args()

    if args.save:
        _run_save_mode(args.save)
        return

    if not args.question:
        parser.error("É necessário fornecer uma pergunta (ou --save para salvar resposta).")

    if args.mock:
        today = date.today().isoformat()
        content = MOCK_INSIGHT.format(date=today)
        insight_path = _insight_path(args.question)
        abs_path = Path(VAULT_PATH) / insight_path
        abs_path.parent.mkdir(parents=True, exist_ok=True)
        abs_path.write_text(content, encoding="utf-8")
        print(f"[mock] Nota de insight salva em: {abs_path}")
        print(f"\n--- Insight salvo ---")
        print(f"Vault : {VAULT_PATH}")
        print(f"Nota  : {insight_path}")
        return

    if args.prompt:
        _run_prompt_mode(args.question)
        return

    saved_path = _run_loop(args.question, folder=args.folder, no_save=args.no_save)

    print(f"\n--- Concluído ---")
    if args.no_save:
        print(f"Modo --no-save: nenhum arquivo foi criado no vault.")
    else:
        print(f"Vault : {VAULT_PATH}")
        print(f"Nota  : {saved_path}")
        print(f"Abra o Obsidian para ver o grafo de links gerado.")


if __name__ == "__main__":
    main()

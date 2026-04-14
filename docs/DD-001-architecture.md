---
title: "DD-001 — Knowledge Graph Agent"
date: 2026-04-07
tags: [design-doc, knowledge-graph, arquitetura, agente-python, agente, obsidian, referencia]
status: Current
type: design-doc
---

# DD-001 — Knowledge Graph Agent

| Campo | Valor |
|---|---|
| **Status** | Current |
| **Data inicial** | 2026-04-07 |
| **Última atualização** | 2026-04-07 |
| **Autor** | Pietro Zuchinali |
| **Revisores** | — |

---

## Problema que resolve

O vault Obsidian acumula notas de discovery, decisões de produto, transcrições de reuniões e feedbacks de clientes, mas **não há mecanismo para sintetizar esse conhecimento de forma rápida** quando surge uma pergunta de produto.

Sem o agente, responder perguntas como _"que padrões existem entre entrevistas de clientes e nosso roadmap?"_ exige abrir dezenas de notas manualmente, comparar conteúdo e escrever a síntese do zero — um processo que leva horas e raramente acontece na prática.

O agente resolve isso ao:
1. Navegar o vault programaticamente com ferramentas de busca e leitura
2. Sintetizar uma resposta rica com referências às notas consultadas
3. Salvar o resultado como uma nova nota no vault, fortalecendo o grafo de links `[[]]`

---

## Decisão de arquitetura

### Leitura direta de `.md` — modo permanente

Toda navegação do vault usa **Python puro + leitura direta de arquivos `.md`**. Não há dependência de CLI externo.

A investigação de alternativas concluiu:

1. **`npm install -g obsidian-cli`** — o pacote instala o mesmo gerenciador de vaults do pip. Não oferece `search`, `read` ou `tags`.
2. **`pip install obsidian-cli` v1.0.2** — gerencia registros de vaults no Obsidian. Comandos: `ls`, `open`, `rm`, `new`, `template`. Sem busca.
3. **Repositório Aiden-Jeon** (CLI com busca real) — requer compilação manual do fonte Go. Sem pacote publicado.

**Decisão final:** `OBSIDIAN_CLI_AVAILABLE` permanece `False`. Reavaliar apenas se surgir pacote npm/pip com `search` nativo.

**Trade-offs aceitos:**
- Busca é textual (não indexada) — para vaults grandes pode ser lenta
- Sem acesso ao índice interno do Obsidian (backlinks calculados, grafo completo)
- Funciona completamente offline, sem dependência de processo externo

### Sem visualização externa

Decisão explícita de **não gerar HTML externo, JSONs de grafo ou dashboards**. O [[obsidian-graph-view]] nativo já resolve a visualização — e é mantido automaticamente à medida que novas notas com links `[[]]` são adicionadas ao vault.

### API key permanente no Windows

A `ANTHROPIC_API_KEY` está configurada permanentemente na variável de ambiente do usuário Windows (`[System.Environment]::SetEnvironmentVariable(..., 'User')`). Não é necessário exportar por sessão.

---

## Componentes implementados

### `agent.py` — agentic loop principal

Ponto de entrada via CLI. Responsabilidades:
- Receber a pergunta via `argparse`
- Montar e gerenciar o histórico de mensagens para a Anthropic API
- Executar o loop `tool_use → resultado → tool_use` até `end_turn`
- Capturar o caminho da nota salva via `obsidian_write`

**Flags disponíveis:**

| Flag | Comportamento |
|---|---|
| *(nenhuma)* | Executa o agente completo via API e salva nota em `insights/` |
| `--mock` | Resposta mockada sem chamar a API — útil para testes |
| `--prompt` | Busca notas e monta prompt estruturado para colar no Claude Code (sem API key) |
| `--no-save` | Executa via API, imprime a nota no terminal sem salvar no vault |
| `--folder PASTA` | Salva a nota na pasta especificada em vez de `insights/` |
| `--save CAMINHO` | Lê Markdown do stdin e salva como nota no vault (complementa `--prompt`) |

**Exemplos:**
```bash
al "que padrões existem entre entrevistas e roadmap?"
al "flavors BV e segmentação de SKUs" --no-save
al "decisão de arquitetura" --folder plataforma/arquitetura
al "flavors BV" --prompt
al --save insights/2026-04-07-flavors-bv.md
```

### `tools.py` — ferramentas do agente

Implementa as 5 ferramentas expostas ao agente via tool use da Anthropic API. Todas operam via Python puro (fallback permanente):

| Ferramenta | Implementação | Notas |
|---|---|---|
| `obsidian_search(query, tags)` | `Path.rglob("*.md")` + busca textual | Filtra por tags via frontmatter YAML |
| `obsidian_read(path)` | `Path.read_text` | Inclui busca case-insensitive por nome |
| `obsidian_list_tags()` | Parse de frontmatter YAML | Retorna tags com contagem de ocorrências |
| `obsidian_list_notes(folder)` | `Path.rglob` por pasta | |
| `obsidian_write(path, content)` | `Path.write_text` | Cria pastas intermediárias automaticamente |

Cada chamada loga o modo em uso: `[fallback] obsidian_search — termo`.

### `config.py` — constantes centralizadas

```python
VAULT_PATH      = r"C:\Users\pzuch\vault_localiza"
ANTHROPIC_MODEL = "claude-opus-4-6"
INSIGHTS_DIR    = "insights"
OBSIDIAN_CLI_AVAILABLE = shutil.which("obsidian-cli") is not None  # → False
```

### `agent_system_prompt.md` — system prompt

Define o contexto da Localiza Labs, os domínios do produto, o fluxo de trabalho esperado do agente e o formato exato da nota de insight a ser salva (frontmatter YAML + seções padronizadas).

### `bin\al.cmd` — command wrapper

```bat
@echo off
cd /d C:\Users\pzuch\knowledge-graph-agent
python agent.py %*
```

Localizado em `C:\Users\pzuch\bin\al.cmd`, com `C:\Users\pzuch\bin` no PATH do usuário. Permite chamar o agente de qualquer pasta com `al "pergunta"`.

### Vault Obsidian — `vault_localiza/`

```
vault_localiza/
├── AKGL (Agent Knowledge Graph Localiza)/   ← docs do sistema (este arquivo)
├── daily/                                   ← daily notes
├── insights/                                ← saída do agente
├── plataforma/
│   └── arquitetura/                         ← ADRs e design docs
└── referencias/                             ← reuniões, transcrições
```

---

## Modos de operação

### Modo padrão (com API)

```
al "pergunta"
    │
    ├── Anthropic API (claude-opus-4-6) — agentic loop
    │       ├── obsidian_list_tags
    │       ├── obsidian_search (n×)
    │       ├── obsidian_list_notes
    │       ├── obsidian_read (n×)
    │       └── obsidian_write → vault/insights/YYYY-MM-DD-slug.md
    │
    └── Graph View do Obsidian (links [[]] visíveis automaticamente)
```

### Modo `--prompt` (sem API key)

```
al "pergunta" --prompt
    │
    ├── Busca local no vault (Python puro)
    ├── Monta prompt estruturado com notas encontradas
    ├── Imprime no terminal
    │
    └── Usuário cola no Claude Code → recebe resposta
              │
              └── al --save insights/YYYY-MM-DD-slug.md  (cola via stdin)
```

---

## O que NÃO foi implementado e por quê

### Obsidian CLI como dependência
**Por quê não**: nenhum pacote publicado oferece as operações necessárias (`search`, `read`, `tags`).
**Trade-off aceito**: sem acesso ao índice do Obsidian (backlinks, grafo completo). Busca é textual via filesystem.

### `obsidian_list_backlinks(note)`
**Por quê não**: requereria o índice interno do Obsidian, acessível apenas via CLI com busca real.
**Impacto**: o agente não consegue ver quais notas apontam para uma nota específica.

### HTML externo e visualize.py
**Por quê não**: o [[obsidian-graph-view]] nativo é superior. Removido antes da primeira versão.

### Busca semântica (embeddings)
**Por quê não**: complexidade não justificada para vault pessoal. Reavaliar após ~200 notas.

### Memória entre sessões
**Por quê não**: as notas no vault *são* a memória. O agente lê insights anteriores via `obsidian_read`.

---

## Próximos passos

- [x] Fallback Python puro como modo permanente — sem dependência de CLI externo
- [x] `ANTHROPIC_API_KEY` configurada permanentemente no Windows
- [x] Agente testado e funcional com vault real (reunião Austin × Pietro)
- [x] Command wrapper `al` disponível em qualquer pasta do terminal
- [x] Modo `--prompt` para operação sem custo de API
- [ ] Criar notas estruturadas no vault (entrevistas, decisões, feedbacks de produto)
- [ ] Adicionar `obsidian_list_backlinks(note)` se surgir CLI com busca publicada
- [ ] Avaliar busca semântica (embeddings) quando vault superar ~200 notas

---

Relacionado: [[sistema-knowledge-graph]], [[claude-code]]

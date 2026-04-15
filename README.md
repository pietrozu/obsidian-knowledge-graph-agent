# Agente de Síntese do Vault Obsidian — Localiza Labs

Agente Python que responde perguntas em linguagem natural sobre seu vault Obsidian.
Ele lê suas notas, sintetiza uma resposta e salva o resultado como uma nota Markdown
diretamente no vault — com links `[[]]` que fortalecem o grafo nativo do Obsidian.

## Como funciona

```
python agent.py "sua pergunta"
        │
        ├─ obsidian_list_tags      ← entende a taxonomia do vault
        ├─ obsidian_search (n×)    ← busca notas relevantes
        ├─ obsidian_list_notes     ← explora pastas específicas
        ├─ obsidian_read (n×)      ← lê o conteúdo das notas
        └─ obsidian_write          ← salva insight em ~/vault/insights/
```

O Obsidian é a única fonte de verdade. Sem JSON externo, sem HTML, sem visualizações fora do vault.

## Instalação

```bash
pip install -r requirements.txt
```

### Sobre o Obsidian CLI

O agente usa leitura direta de arquivos `.md` via Python puro (fallback). Nenhum CLI externo é necessário para rodar o projeto.

O npm `obsidian-cli` e o pip `obsidian-cli` foram investigados e não oferecem os comandos `search`, `read` ou `tags` necessários. A arquitetura em `tools.py` está preparada para migrar para CLI quando disponível — basta que `OBSIDIAN_CLI_AVAILABLE` retorne `True` via `shutil.which("obsidian-cli")`.

### Configurar a API Key

```bash
export ANTHROPIC_API_KEY="sk-ant-..."
```

No Windows (PowerShell):

```powershell
$env:ANTHROPIC_API_KEY="sk-ant-..."
```

## Uso

```bash
# Pergunta real (requer ANTHROPIC_API_KEY e obsidian-cli)
python agent.py "que padrões existem entre entrevistas de clientes e decisões de roadmap?"

# Teste sem API (modo mock)
python agent.py "quais são os riscos da migração do ERP?" --mock
```

O insight é salvo automaticamente em:

```
~/vault/insights/YYYY-MM-DD-slug-da-pergunta.md
```

Abra o Obsidian e a nota aparecerá no grafo, conectada pelas referências `[[]]` inseridas pelo agente.

## Estrutura recomendada do vault

```
~/vault/
├── discovery/          ← notas de entrevistas, pesquisas, feedbacks
├── decisoes/           ← ADRs e decisões de produto
├── roadmap/            ← épicos, features, trimestres
├── manutencao/         ← domínio de manutenção
├── multas/             ← domínio de multas
├── telemetria/         ← domínio de telemetria
├── integracoes/        ← domínio de integrações
└── insights/           ← ← ← notas geradas pelo agente
```

## Estrutura do projeto

```
knowledge-graph-agent/
├── agent.py                 ← agentic loop principal
├── tools.py                 ← funções que chamam o obsidian-cli
├── config.py                ← constantes (vault path, modelo, etc.)
├── agent_system_prompt.md   ← system prompt do agente
├── requirements.txt
├── CLAUDE.md
└── README.md
```

## Atalho global (Windows)

Copie `scripts/al.cmd` para uma pasta no seu PATH (ex: `C:\Users\<user>\bin\`) para chamar o agente de qualquer lugar no terminal:

```cmd
al "que padrões existem entre entrevistas e roadmap?"
```

## Configuração (`config.py`)

| Variável         | Padrão           | Descrição                          |
|------------------|------------------|------------------------------------|
| `VAULT_PATH`     | `~/vault`        | Caminho do vault Obsidian          |
| `OBSIDIAN_CLI`   | `obsidian-cli`   | Nome do executável CLI             |
| `ANTHROPIC_MODEL`| `claude-opus-4-6`| Modelo usado nas chamadas de API   |
| `INSIGHTS_DIR`   | `insights`       | Pasta dos insights dentro do vault |

import shutil

VAULT_PATH      = r"C:\Users\pzuch\vault_localiza"
ANTHROPIC_MODEL = "claude-opus-4-6"
INSIGHTS_DIR    = "insights"   # pasta relativa dentro do vault

# O npm obsidian-cli (Node.js) teria suporte a search/read/tags.
# O pip obsidian-cli só gerencia registro de vaults — não serve para busca.
# Todas as operações de busca/leitura/listagem usam leitura direta de .md.
OBSIDIAN_CLI_AVAILABLE = shutil.which("obsidian-cli") is not None

import os
import shutil
from pathlib import Path

VAULT_PATH      = os.environ.get('VAULT_PATH', str(Path.home() / 'vault'))
ANTHROPIC_MODEL = 'claude-opus-4-6'
INSIGHTS_DIR    = 'insights'
OBSIDIAN_CLI_AVAILABLE = shutil.which('obsidian-cli') is not None

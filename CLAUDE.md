# Projeto: Agente de Síntese do Vault Obsidian — Localiza Labs

## Contexto
Sou Pietro, PO Especialista na Localiza Labs, responsável pela
plataforma B2B de gestão de frota. Estou construindo um agente que
responde perguntas sobre meu vault Obsidian, sintetizando notas de
discovery, decisões de produto, dependências entre domínios e
feedbacks de clientes.

## Arquitetura
O Obsidian é a única fonte de verdade: notas, links e visualização
de grafo acontecem dentro dele. O agente navega o vault via
Obsidian CLI, sintetiza uma resposta e salva o resultado como uma
nota Markdown diretamente no vault — incluindo links [[]] que
fortalecem o grafo nativo do Obsidian.

**Sem HTML externo. Sem JSON de grafo. Sem visualize.py.**

## Objetivo deste repositório
Agente Python que usa a Anthropic API com tool use para navegar um
vault Obsidian e gerar notas de insight em Markdown, salvas
diretamente na pasta `insights/` do vault.

## Stack
- Python 3.11+
- Anthropic SDK (anthropic>=0.40.0)
- Obsidian CLI para leitura e escrita no vault

## Vault Obsidian
Localizado em: ~/vault/
Domínios principais: manutencao, multas, telemetria, integracoes
Pasta de insights gerados: ~/vault/insights/

## Comandos úteis
- python agent.py "sua pergunta" — navega o vault e salva insight
- python agent.py "sua pergunta" --mock — testa sem chamar a API
- pip install -r requirements.txt — instala dependências

## Convenções
- Notas do vault sempre em português
- Insights salvos como `insights/YYYY-MM-DD-slug.md`
- Links [[nome-da-nota]] usados nas respostas para fortalecer o grafo
- Nunca commitar a ANTHROPIC_API_KEY no código

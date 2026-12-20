#!/bin/sh
# Pull the Pi's models and create the "deepglottt-main" alias the gateway falls back to.
set -e
cd "$(dirname "$0")"
docker compose -f compose.yaml up -d ollama
for model in gemma4:e2b embeddinggemma; do
  docker exec deepglottt-ollama ollama pull "$model"
done
docker exec deepglottt-ollama ollama cp gemma4:e2b deepglottt-main
docker exec deepglottt-ollama ollama list

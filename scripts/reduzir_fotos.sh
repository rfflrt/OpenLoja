#!/usr/bin/env bash
# Reduz para 1600px as fotos de produtos enviadas antes do limite existir
# (ver src/openloja/reduzir_fotos.py). Roda dentro do container da loja,
# com ela no ar, depois de copiar as imagens para backups/.
#
# Uso (na pasta do repositório, no PC servidor):
#   scripts/reduzir_fotos.sh             # backup das imagens + redução
#   scripts/reduzir_fotos.sh --simular   # só lista o que seria reduzido
set -euo pipefail

cd "$(dirname "$0")/.."

if [[ -z "$(docker compose ps -q web)" ]]; then
  echo "A loja não está rodando. Suba com: docker compose up -d" >&2
  exit 1
fi

if [[ "${1:-}" != "--simular" ]]; then
  backup="backups/$(date +%F_%H%M%S)_antes-de-reduzir-fotos"
  mkdir -p "$backup"
  echo "==> Copiando as imagens para $backup"
  docker compose cp web:/data/images "$backup/"
fi

echo "==> Reduzindo as fotos"
docker compose exec web python -m openloja.reduzir_fotos "$@"

if [[ -n "${backup:-}" ]]; then
  echo
  echo "Se algo ficar errado, para voltar as fotos originais:"
  echo "  docker compose cp $backup/images/. web:/data/images/"
  echo "  docker compose exec -u root web chown -R app:app /data/images"
fi

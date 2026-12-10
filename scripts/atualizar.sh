#!/usr/bin/env bash
# Atualiza a loja em produção (Docker Compose): baixa o código novo,
# reconstrói a imagem, faz backup do banco e das imagens e sobe a versão
# nova. As migrações do banco rodam sozinhas quando o app inicia.
#
# Uso (na pasta do repositório, no PC servidor):
#   scripts/atualizar.sh              # atualiza para a última versão da main
#   scripts/atualizar.sh --sem-pull   # só reconstrói o código que já está aqui
#
# Backups ficam em backups/AAAA-MM-DD_HHMMSS (os 10 mais recentes são mantidos).
# Para voltar atrás, veja a mensagem impressa se a atualização falhar.
set -euo pipefail

cd "$(dirname "$0")/.."

MANTER_BACKUPS=10
PULL=true
[[ "${1:-}" == "--sem-pull" ]] && PULL=false

versao_anterior=$(git rev-parse --short HEAD)

if $PULL; then
  echo "==> Baixando o código novo"
  git pull --ff-only
fi
versao_nova=$(git rev-parse --short HEAD)

# a imagem é construída com o app ainda no ar, para ficar fora do ar só
# durante o backup e o reinício
echo "==> Construindo a imagem ($versao_anterior -> $versao_nova)"
docker compose build

backup=""
if [[ -n "$(docker compose ps -a -q web)" ]]; then
  echo "==> Parando o app para o backup"
  docker compose stop web

  backup="backups/$(date +%F_%H%M%S)"
  mkdir -p "$backup"
  echo "==> Copiando banco e imagens para $backup"
  docker compose cp web:/data "$backup/"
  echo "$versao_anterior" > "$backup/versao.txt"

  # apaga os backups mais antigos. Só bash puro: `head -n -N` e `xargs -r`
  # não existem no macOS. O glob vem em ordem alfabética, que para nomes
  # AAAA-MM-DD_HHMMSS é a ordem cronológica.
  existentes=(backups/*/)
  excesso=$((${#existentes[@]} - MANTER_BACKUPS))
  for ((i = 0; i < excesso; i++)); do
    rm -rf "${existentes[i]}"
  done
else
  echo "==> Primeira instalação: nada para fazer backup"
fi

echo "==> Subindo a versão nova (as migrações rodam agora)"
docker compose up -d

echo "==> Aguardando o app responder"
for _ in $(seq 1 30); do
  estado=$(docker inspect --format '{{.State.Health.Status}}' \
    "$(docker compose ps -q web)" 2>/dev/null || echo "?")
  if [[ "$estado" == "healthy" ]]; then
    echo "==> OK: versão $versao_nova no ar"
    exit 0
  fi
  sleep 2
done

echo
echo "ERRO: o app não respondeu. Últimas linhas do log:"
docker compose logs --tail 40 web
if [[ -n "$backup" ]]; then
  cat <<EOF

Para voltar para a versão anterior ($versao_anterior) com os dados do backup:
  docker compose stop web
  git checkout $versao_anterior
  docker compose build
  docker compose run --rm --no-deps --user root -v "\$PWD/$backup/data:/backup:ro" \\
    web sh -c 'rm -rf /data/* && cp -a /backup/. /data/ && chown -R app:app /data'
  docker compose up -d
(depois, para voltar a seguir a main: git checkout main)
EOF
fi
exit 1

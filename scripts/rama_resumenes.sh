#!/usr/bin/env bash
# Gestiona la rama claude/resumenes, donde la tarea programada publica los resúmenes.
#
#   scripts/rama_resumenes.sh preparar   # deja la rama en ../rama-resumenes (la crea si no existe)
#   scripts/rama_resumenes.sh publicar   # commit + push de lo que haya en ../rama-resumenes/resumenes
set -euo pipefail

RAMA="claude/resumenes"
DIR="${RAMA_DIR:-../rama-resumenes}"

case "${1:-}" in
  preparar)
    if [ -d "$DIR" ]; then
      echo "Ya existe $DIR"
    elif git ls-remote --exit-code --heads origin "$RAMA" >/dev/null 2>&1; then
      git fetch -q origin "$RAMA"
      git worktree add -q -B "$RAMA" "$DIR" "origin/$RAMA"
    else
      # Primera vez: rama huérfana, sin el código de la app
      git worktree add -q --detach "$DIR"
      (
        cd "$DIR"
        git checkout -q --orphan "$RAMA"
        git rm -rq --cached . && git clean -fdq
        printf '# Resúmenes de daily-news\n\nGenerados cada día por una tarea programada de Claude Code.\nLa app los importa desde aquí. No editar a mano.\n' > README.md
        git add README.md
      )
    fi
    mkdir -p "$DIR/resumenes"
    echo "Rama $RAMA lista en $DIR"
    ;;
  publicar)
    cd "$DIR"
    git add -A
    if git diff --cached --quiet; then
      echo "Nada que publicar"
      exit 0
    fi
    git commit -q -m "Resúmenes $(date -u +%Y-%m-%d)"
    git push -q origin "HEAD:$RAMA"
    echo "Publicado en $RAMA: $(git log --oneline -1)"
    ;;
  *)
    echo "Uso: $0 preparar|publicar" >&2
    exit 2
    ;;
esac

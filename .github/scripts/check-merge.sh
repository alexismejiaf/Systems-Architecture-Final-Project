#!/usr/bin/env bash
set -euo pipefail

base=$(git rev-parse --verify "${1}^{commit}")
head=$(git rev-parse --verify "${2}^{commit}")
echo "Base $base | PR $head"

# merge-tree devuelve 1 si hay conflictos y otro código si falla Git.
if tree=$(git merge-tree --write-tree --name-only "$base" "$head"); then
  echo "Git puede fusionar las ramas."
else
  code=$?
  if [[ $code == 1 ]]; then
    echo "Conflictos de merge. Actualiza la rama y resuelve los archivos indicados."
    printf '%s\n' "$tree"
  fi
  exit "$code"
fi

# Revisar únicamente líneas añadidas al resultado, sin penalizar espacios o CRLF.
git -c core.whitespace=-blank-at-eol,-blank-at-eof,-space-before-tab \
  diff --check "$base" "$tree"
echo "Sin marcadores de conflicto nuevos."

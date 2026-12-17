#!/usr/bin/env bash
set -euo pipefail

# Copiar la comprobación al directorio Git permite usarla en cualquier rama.
root=$(git rev-parse --show-toplevel)
hooks=$(git rev-parse --git-path hooks)
if git config --get core.hooksPath >/dev/null; then
  echo "Ya existe core.hooksPath. Integra la comprobación con tus hooks actuales." >&2
  exit 1
fi
mkdir -p "$hooks"
target="$hooks/pre-push"
if [[ -L "$target" ]] || { [[ -e "$target" ]] && ! grep -Fxq '# Secunitec pre-push' "$target"; }; then
  echo "Ya existe un hook pre-push propio. Se conserva sin cambios." >&2
  exit 1
fi
tmp=$(mktemp "$hooks/pre-push.XXXXXX")
trap 'rm -f "$tmp"' EXIT
{
  cat <<'HOOK'
#!/usr/bin/env bash
# Secunitec pre-push
set -euo pipefail
[[ "$1" == origin ]] || exit 0

check_merge() (
HOOK
  cat "$root/.github/scripts/check-merge.sh"
  cat <<'HOOK'

)

base=
while read -r local_ref local_sha remote_ref remote_sha; do
  [[ "$remote_ref" == refs/heads/* && ! "$local_sha" =~ ^0+$ ]] || continue
  if [[ -z "$base" ]]; then
    git fetch --no-tags --no-write-fetch-head origin refs/heads/main:refs/remotes/origin/main </dev/null
    base=$(git rev-parse refs/remotes/origin/main)
  fi
  echo "Verificando $remote_ref contra origin/main..."
  check_merge "$base" "$local_sha" </dev/null
done
HOOK
} > "$tmp"
chmod +x "$tmp"
mv "$tmp" "$target"
echo "Verificación instalada en $target"

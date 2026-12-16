#!/bin/sh
# Captura `docker stats` a CSV mientras corre una prueba (Método USE, Fase 3).
#
# MODO 1 · acompañando una prueba (recomendado; se detiene solo al terminar el comando):
#   sh tests/docker_stats.sh k6     -- k6 run tests/k6/stress_rate_limit.js
#   sh tests/docker_stats.sh jmeter -- sh tests/jmeter/run.sh
#
# MODO 2 · manual (termina con Ctrl+C):
#   sh tests/docker_stats.sh k6
#
# SALIDA (en la raíz del repo):
#   docs/docker_stats/<etiqueta>_<fecha>.csv           muestras crudas
#   docs/docker_stats/<etiqueta>_<fecha>_resumen.csv   promedio y máximo por contenedor

set -u
cd "$(dirname "$0")/.." || exit 1

LABEL="${1:-}"
[ -n "$LABEL" ] || { sed -n '2,20p' "$0" | sed 's/^# \{0,1\}//' >&2; exit 2; }
shift
CMD_MODE=0
if [ "${1:-}" = "--" ]; then shift; CMD_MODE=1; [ $# -gt 0 ] || { echo "Falta el comando después de --" >&2; exit 2; }; fi

INTERVAL="${INTERVAL:-2}"
DEFAULT="secunitec-api-gateway-1 secunitec-identity-api-1 secunitec-billing-api-1 secunitec-opa-1 secunitec-sql-1 secunitec-mongo-1"
WANTED="${CONTAINERS:-$DEFAULT}"

command -v docker >/dev/null 2>&1 || { echo "No se encontró 'docker' en el PATH." >&2; exit 1; }
RUNNING="$(docker ps --format '{{.Names}}' 2>/dev/null)" || { echo "No se pudo consultar Docker (¿está corriendo?)." >&2; exit 1; }
CONTAINERS=""
for c in $WANTED; do
  if printf '%s\n' "$RUNNING" | grep -qx "$c"; then CONTAINERS="$CONTAINERS $c"
  else echo "AVISO: el contenedor $c no está corriendo; se omite." >&2; fi
done
[ -n "$CONTAINERS" ] || { echo "Ningún contenedor de la lista está corriendo. Levanta la plataforma con: docker compose up -d" >&2; exit 1; }

mkdir -p docs/docker_stats
STAMP="$(date +%Y%m%d_%H%M%S)"
OUT="docs/docker_stats/${LABEL}_${STAMP}.csv"
SUM="docs/docker_stats/${LABEL}_${STAMP}_resumen.csv"
echo "timestamp,container,cpu_pct,mem_usage,mem_pct,net_io,block_io,pids" > "$OUT"

sample_loop() {
  while :; do
    t0=$(date +%s)
    ts=$(date -u +%Y-%m-%dT%H:%M:%SZ)
    # shellcheck disable=SC2086
    docker stats --no-stream --format '{{.Name}},{{.CPUPerc}},{{.MemUsage}},{{.MemPerc}},{{.NetIO}},{{.BlockIO}},{{.PIDs}}' $CONTAINERS 2>/dev/null |
      awk -F, -v ts="$ts" 'BEGIN{OFS=","} NF>=7 {gsub("%","",$2); gsub("%","",$4); print ts,$1,$2,"\""$3"\"",$4,"\""$5"\"","\""$6"\"",$7}' >> "$OUT"
    el=$(( $(date +%s) - t0 ))
    [ "$el" -lt "$INTERVAL" ] && sleep $(( INTERVAL - el ))
  done
}

summary() {
  awk -F, 'NR>1 && $3 ~ /^[0-9.]+$/ { n[$2]++; c[$2]+=$3; m[$2]+=$5; if($3>cm[$2])cm[$2]=$3; if($5>mm[$2])mm[$2]=$5 }
    END { print "container,samples,cpu_avg_pct,cpu_max_pct,mem_avg_pct,mem_max_pct";
          for (k in n) printf "%s,%d,%.2f,%.2f,%.2f,%.2f\n", k, n[k], c[k]/n[k], cm[k], m[k]/n[k], mm[k] }' "$OUT" | { IFS= read -r h; echo "$h"; sort; } > "$SUM"
  echo ""; echo "=== Utilización por contenedor (Método USE · U) ==="
  column -s, -t "$SUM" 2>/dev/null || cat "$SUM"
  echo ""; echo "Muestras: $OUT"; echo "Resumen : $SUM"
}

DONE=0; SP=""
cleanup() {
  [ "$DONE" = 1 ] && return; DONE=1
  [ -n "$SP" ] && kill "$SP" 2>/dev/null
  summary
}
trap 'cleanup; exit 130' INT
trap 'cleanup; exit 143' TERM
trap cleanup EXIT

echo "Capturando docker stats cada ~${INTERVAL}s de:$CONTAINERS"
if [ "$CMD_MODE" = 1 ]; then
  sample_loop & SP=$!
  "$@"; RC=$?
  echo "Comando terminado (código $RC)."
  exit "$RC"
else
  echo "Presiona Ctrl+C para detener."
  sample_loop
fi

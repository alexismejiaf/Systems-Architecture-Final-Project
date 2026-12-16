#!/bin/sh
# Ejecuta el plan E2E de JMeter en modo CLI y genera el Reporte HTML (Dashboard).
# Uso (desde la raíz del repo, con la plataforma levantada):  sh tests/jmeter/run.sh
# Las contraseñas se leen de .env y se pasan a JMeter por un archivo temporal (modo 600), nunca por Git.
set -eu
cd "$(dirname "$0")"
ENV_FILE="../../.env"
[ -f "$ENV_FILE" ] || { echo "No existe $ENV_FILE. Ejecuta primero: sh init-env.sh" >&2; exit 1; }
get() { grep "^$1=" "$ENV_FILE" | head -n1 | cut -d= -f2-; }

umask 077
PROPS="$(mktemp)"
trap 'rm -f "$PROPS"' EXIT
{
  echo "host=localhost"
  echo "port=$(get GATEWAY_PORT)"
  echo "adminPass=$(get ADMIN_PASS)"
  echo "facturadorPass=$(get TEST_PASS)"
  echo "auditorPass=$(get AUDITOR_PASS)"
  echo "clientePass=$(get CLIENTE_PASS)"
} > "$PROPS"
cat report.properties >> "$PROPS"

rm -rf results report_html && mkdir -p results
jmeter -n -t secunitec_e2e.jmx -q "$PROPS" -l results/results.jtl -j results/jmeter.log -e -o report_html "$@"
python3 resumen.py results/results.jtl report_html
echo "Reporte HTML: $(pwd)/report_html/index.html"
echo "Resumen Fase 3: $(pwd)/report_html/resumen_fase3.html"

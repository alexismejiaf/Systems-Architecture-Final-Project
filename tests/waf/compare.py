#!/usr/bin/env python3
"""Comparación local reproducible de Fase 4. Python 3.9+, sin dependencias externas."""
import argparse
import csv
import datetime as dt
import http.client
import json
import math
import os
from pathlib import Path
import re
import statistics
import subprocess
import threading
import time
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[2]
ATTACKS = {"xss": ("q", "<script>alert(1)</script>"),
           "sqli": ("id", "1 UNION SELECT NULL"),
           "traversal": ("file", "../../../../etc/passwd")}


def utc():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def run(args, cwd, mode=None):
    env = os.environ.copy()
    if mode is not None:
        env["WAF_RULE_ENGINE"] = mode
    try:
        proc = subprocess.run(args, cwd=cwd, env=env, text=True,
                              capture_output=True, timeout=120, check=True)
        return proc.stdout
    except (subprocess.SubprocessError, OSError) as exc:
        # No mostrar stdout/stderr podría contener secretos de Compose.
        raise RuntimeError("Falló " + " ".join(args[:4]) +
                           "; revisa Docker Desktop y el estado de los contenedores.") from exc


def compose(cwd, *args, mode=None):
    return run(["docker", "compose", *args], cwd, mode)


def get_config(cwd):
    # Solo se procesa en memoria; nunca se guarda ni imprime la configuración expandida.
    return json.loads(compose(cwd, "config", "--format", "json"))["services"]


def get_port(services, service):
    ports = services[service].get("ports", [])
    for port in ports:
        if int(port["target"]) == 8080 and port.get("host_ip") in ("127.0.0.1", "localhost"):
            return int(port["published"])
    raise RuntimeError("No se encontró publicación local de puerto 8080 en " + service)


def request(port, path="/", method="GET"):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    start = time.perf_counter()
    try:
        conn.request(method, path, headers={"User-Agent": "Secunitec-Fase4/1.0"})
        response = conn.getresponse()
        response.read()
        return {"status": response.status,
                "latency_ms": round((time.perf_counter() - start) * 1000, 3),
                "server_header_present": response.getheader("Server") is not None,
                "server_header": response.getheader("Server") or "",
                "x_powered_by_present": response.getheader("X-Powered-By") is not None,
                "x_content_type_options": response.getheader("X-Content-Type-Options") or "",
                "x_frame_options": response.getheader("X-Frame-Options") or "",
                "csp_present": bool(response.getheader("Content-Security-Policy")),
                "trace_id": response.getheader("X-Trace-Id") or ""}
    finally:
        conn.close()


def wait_http(port, timeout=120):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            if request(port)["status"] == 200:
                return
        except (OSError, http.client.HTTPException):
            pass
        time.sleep(2)
    raise RuntimeError("El servicio local no respondió HTTP 200 antes del tiempo límite.")


def set_mode(cwd, port, mode):
    compose(cwd, "up", "-d", "--no-deps", "--force-recreate", "waf", mode=mode)
    wait_http(port)
    active = compose(cwd, "exec", "-T", "waf", "printenv", "MODSEC_RULE_ENGINE",
                     mode=mode).strip()
    if active != mode:
        raise RuntimeError("El motor activo no coincide con " + mode)


def p95(values):
    ordered = sorted(values)
    return ordered[math.ceil(0.95 * len(ordered)) - 1]


def mib(value):
    match = re.fullmatch(r"([\d.]+)\s*([A-Za-z]+)", value.strip())
    if not match:
        raise ValueError("Formato de memoria desconocido")
    units = {"B": 1, "kB": 1000, "KB": 1000, "MB": 1000**2, "GB": 1000**3,
             "TB": 1000**4, "KiB": 1024, "MiB": 1024**2, "GiB": 1024**3,
             "TiB": 1024**4}
    return float(match[1]) * units[match[2]] / 1024**2


def monitor(cwd, mode, ids, stop, rows, errors):
    while not stop.is_set():
        try:
            raw = run(["docker", "stats", "--no-stream", "--format", "{{json .}}",
                       *ids.values()], cwd)
            for line in raw.splitlines():
                item = json.loads(line)
                service = next((name for name, cid in ids.items()
                                if cid.startswith(item["ID"]) or item["ID"].startswith(cid)), None)
                if service is None:
                    continue
                rows.append({"mode": mode, "timestamp": utc(), "service": service,
                             "cpu_pct": float(item["CPUPerc"].rstrip("%")),
                             "memory_mib": round(mib(item["MemUsage"].split("/")[0]), 3),
                             "memory_pct": float(item["MemPerc"].rstrip("%"))})
        except (RuntimeError, ValueError, KeyError, StopIteration) as exc:
            errors.append(type(exc).__name__)
            return
        stop.wait(1)


def rules_summary(logs):
    # Solo IDs, modo y señales de bloqueo: no se exportan cabeceras, objetos
    # JSON de auditoría, credenciales, ni payloads encontrados en logs arbitrarios.
    normalized = logs.replace(r'\"', '"')
    ids = set(re.findall(r'\[id\s+"(\d{6})"\]', normalized))
    ids.update(re.findall(r'"(?:ruleId|rule_id|id)"\s*:\s*"?(\d{6})\b',
                          normalized, flags=re.IGNORECASE))
    modes = set(re.findall(r'"engine_mode"\s*:\s*"([^"]+)"', normalized, re.I))
    return {"rule_ids": sorted(ids),
            "xss_rule": any(i.startswith("941") for i in ids),
            "sqli_rule": any(i.startswith("942") for i in ids),
            "anomaly_rule": "949110" in ids,
            "access_denied_403": bool(re.search(r"Access denied with code 403", normalized, re.I)),
            "engine_modes_logged": sorted(modes)}


def write_csv(path, rows):
    if rows:
        with path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)


def measure(cwd, port, mode, count, delay, window, output):
    print(f"\n[{mode}] Calentamiento y pruebas controladas...", flush=True)
    start = utc()
    services = ("api-gateway",) if mode == "baseline" else ("api-gateway", "waf")
    ids = {s: compose(cwd, "ps", "-q", s).strip() for s in services}
    if any(not i or "\n" in i for i in ids.values()):
        raise RuntimeError("Se esperaba exactamente un contenedor activo por servicio.")
    # Calentamiento fuera de las métricas; esperar una ventana completa del rate limiter.
    wait_http(port)
    time.sleep(window + 0.5)
    marker = f"fase4-{mode.lower()}-{int(time.time())}"
    cases = [("legitimo", "/", "GET", 200),
             ("sin_jwt", "/api/facturas/1", "GET", 401)]
    for name, (key, value) in ATTACKS.items():
        cases.append((name, "/?" + urlencode({key: value, "waf_test": marker}),
                      "GET", 403 if mode == "On" else 200))
    cases.append(("metodo_put", "/?waf_test=" + marker, "PUT", 403 if mode == "On" else 405))
    tests = []
    for name, path, method, expected in cases:
        result = request(port, path, method)
        row = {"mode": mode, "case": name, "method": method, "expected": expected,
               "pass": result["status"] == expected, **result}
        tests.append(row)
        print(f"  {name:14} HTTP {result['status']} | esperado {expected}", flush=True)
        time.sleep(delay)
    write_csv(output / f"{mode}-pruebas.csv", tests)

    # Misma carga legítima y ritmo para cada modo, sin JWT y sin cambios de datos.
    time.sleep(window + 0.5)
    stats, errors, timings = [], [], []
    stop = threading.Event()
    worker = threading.Thread(target=monitor, args=(cwd, mode, ids, stop, stats, errors))
    worker.start()
    try:
        print(f"[{mode}] Medición de {count} solicitudes legítimas...", flush=True)
        for index in range(count):
            result = request(port)
            timings.append({"mode": mode, "sample": index + 1, "status": result["status"],
                            "latency_ms": result["latency_ms"]})
            time.sleep(delay)
    finally:
        stop.set()
        worker.join()
    write_csv(output / f"{mode}-latencia.csv", timings)
    write_csv(output / f"{mode}-recursos.csv", stats)

    evidence = None
    if mode != "baseline":
        logs = compose(cwd, "logs", "--since", start, "--no-color", "waf")
        evidence = rules_summary(logs)
        (output / f"{mode}-reglas.json").write_text(json.dumps(evidence, indent=2),
                                                   encoding="utf-8")
    successful = [r["latency_ms"] for r in timings if r["status"] == 200]
    resource_summary = {}
    for service in services:
        samples = [r for r in stats if r["service"] == service]
        if samples:
            resource_summary[service] = {
                "samples": len(samples),
                "cpu_mean_pct": round(statistics.mean(r["cpu_pct"] for r in samples), 3),
                "cpu_peak_pct": max(r["cpu_pct"] for r in samples),
                "memory_mean_mib": round(statistics.mean(r["memory_mib"] for r in samples), 3)}
    rules_ok = (mode == "baseline" or
                bool(evidence["xss_rule"] and evidence["sqli_rule"] and
                     (mode != "On" or evidence["access_denied_403"] or evidence["anomaly_rule"])))
    return {"mode": mode, "tests": tests, "rules": evidence, "rules_ok": rules_ok,
            "benchmark": {"samples": count, "http_200": len(successful),
                          "mean_ms": round(statistics.mean(successful), 3) if successful else None,
                          "p95_ms": p95(successful) if successful else None,
                          "http_429": sum(r["status"] == 429 for r in timings),
                          "http_5xx": sum(r["status"] >= 500 for r in timings)},
            "resources": resource_summary, "monitor_errors": errors,
            "pass": all(r["pass"] for r in tests) and rules_ok and
                    len(successful) == count and not errors and
                    set(resource_summary) == set(services)}


def report(output, results, delay, samples):
    summary = {"timestamp_utc": utc(), "samples_per_mode": samples,
               "delay_seconds": delay, "results": results}
    (output / "resultados.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False),
                                            encoding="utf-8")
    lines = ["# Evidencia empírica — Fase 4", "", f"Fecha UTC: {summary['timestamp_utc']}.",
             f"Misma carga: {samples} GET / por modo, pausa {delay:.3f} s entre peticiones.",
             "Mediciones locales de baja concurrencia; no son una prueba de estrés.", "",
             "## Resultados HTTP",
             "", "| Modo | Prueba | Esperado | Observado | Resultado |",
             "|---|---|---:|---:|---|"]
    for result in results:
        for test in result["tests"]:
            lines.append(f"| {result['mode']} | {test['case']} | {test['expected']} | "
                         f"{test['status']} | {'OK' if test['pass'] else 'REVISAR'} |")
    lines += ["", "## Latencia de solicitudes legítimas (ms)", "",
              "| Modo | HTTP 200 | Media | p95 | HTTP 429 | HTTP 5xx |",
              "|---|---:|---:|---:|---:|---:|"]
    for r in results:
        b = r["benchmark"]
        lines.append(f"| {r['mode']} | {b['http_200']}/{b['samples']} | {b['mean_ms']} | "
                     f"{b['p95_ms']} | {b['http_429']} | {b['http_5xx']} |")
    if len(results) == 2:
        a, b = (r["benchmark"] for r in results)
        if a["http_200"] == b["http_200"] == samples and a["mean_ms"]:
            delta = b["mean_ms"] - a["mean_ms"]
            lines += ["", f"Diferencia On − DetectionOnly: {delta:+.3f} ms de media "
                      f"({100 * delta / a['mean_ms']:+.2f} %).",
                      "Mide el cambio de modo del mismo WAF, no el coste completo de añadir el proxy."]
    lines += ["", "## Recursos durante la carga", "",
              "| Modo | Servicio | Muestras | CPU media (%) | Pico CPU (%) | RAM media (MiB) |",
              "|---|---|---:|---:|---:|---:|"]
    for r in results:
        for service, s in r["resources"].items():
            lines.append(f"| {r['mode']} | {service} | {s['samples']} | {s['cpu_mean_pct']} | "
                         f"{s['cpu_peak_pct']} | {s['memory_mean_mib']} |")
        if r["monitor_errors"]:
            lines.append(f"\nAdvertencia: error de telemetría en {r['mode']}.")
    if len(results) == 2:
        before, after = results
        for service in sorted(set(before["resources"]) & set(after["resources"])):
            a, b = before["resources"][service], after["resources"][service]
            lines.append(f"\n- {service}, On − DetectionOnly: CPU media "
                         f"{b['cpu_mean_pct'] - a['cpu_mean_pct']:+.3f} puntos porcentuales; "
                         f"RAM media {b['memory_mean_mib'] - a['memory_mean_mib']:+.3f} MiB.")
    lines += ["", "## Reglas CRS observadas", ""]
    for r in results:
        if r["rules"] is not None:
            rules = r["rules"]
            lines.append(f"- {r['mode']}: IDs {', '.join(rules['rule_ids']) or 'no identificados'}; "
                         f"XSS={rules['xss_rule']}, SQLi={rules['sqli_rule']}, "
                         f"denegación 403={rules['access_denied_403']}.")
    lines += ["", "## Hardening HTTP (GET /)", "",
              "| Modo | Server presente | X-Powered-By presente | X-Content-Type-Options | X-Frame-Options | CSP presente |",
              "|---|---|---|---|---|---|"]
    for r in results:
        t = r["tests"][0]
        lines.append(f"| {r['mode']} | {t['server_header_present']} | {t['x_powered_by_present']} | "
                     f"{t['x_content_type_options']} | {t['x_frame_options']} | {t['csp_present']} |")
    lines += ["", "La variante Apache puede añadir una cabecera Server; no se considera "
              "suprimida si el encabezado está presente. Verificar este control de Fase 2 por separado.",
              "", "## Veredicto", ""]
    lines += [f"- {r['mode']}: {'OK' if r['pass'] else 'REVISAR resultados o telemetría'}"
              for r in results]
    (output / "informe.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=30)
    parser.add_argument("--project-dir", type=Path, default=ROOT)
    parser.add_argument("--baseline", action="store_true",
                        help="Medir la rama main original, sin servicio waf, ya iniciada.")
    parser.add_argument("--output", type=Path,
                        default=ROOT / "docs/fase4/evidencia")
    args = parser.parse_args()
    if args.samples < 10:
        parser.error("--samples debe ser >= 10")
    cwd = args.project_dir.resolve()
    services = get_config(cwd)
    gateway = services["api-gateway"]
    is_baseline = args.baseline
    if is_baseline and "waf" in services:
        parser.error("--baseline requiere el Compose original sin WAF.")
    if not is_baseline:
        if "waf" not in services or gateway.get("ports"):
            parser.error("Se requiere la rama WAF sin publicación directa del Gateway.")
        if services["waf"]["environment"]["MODSEC_RULE_ENGINE"] != "On":
            parser.error("Configura WAF_RULE_ENGINE=On en .env y en tu entorno antes de comparar.")
    port = get_port(services, "api-gateway" if is_baseline else "waf")
    env = gateway["environment"]
    permit = int(env["RATE_LIMIT_PERMIT_LIMIT"])
    window = float(env["RATE_LIMIT_WINDOW_SECONDS"])
    if permit <= 0 or window <= 0:
        parser.error("Cuota/ventana de Rate Limiting inválida.")
    delay = max(0.5, window / permit * 1.25)
    output = args.output.resolve() / dt.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    output.mkdir(parents=True, exist_ok=False)
    results = []
    restored = is_baseline
    try:
        if is_baseline:
            results.append(measure(cwd, port, "baseline", args.samples, delay, window, output))
        else:
            for mode in ("DetectionOnly", "On"):
                set_mode(cwd, port, mode)
                restored = mode == "On"
                results.append(measure(cwd, port, mode, args.samples, delay, window, output))
    finally:
        if not restored:
            print("Restaurando bloqueo On...", flush=True)
            set_mode(cwd, port, "On")
        if results:
            report(output, results, delay, args.samples)
    print(f"\nEvidencias: {output}")
    return 0 if all(r["pass"] for r in results) else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (RuntimeError, OSError, http.client.HTTPException, ValueError) as error:
        print(f"ERROR: {error}")
        raise SystemExit(1)

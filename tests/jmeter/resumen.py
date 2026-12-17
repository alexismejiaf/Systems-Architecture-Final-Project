#!/usr/bin/env python3
"""Genera report_html/resumen_fase3.html a partir de results/results.jtl (solo biblioteca estándar).
Uso: python3 resumen.py [results/results.jtl] [report_html]"""
import csv, re, sys, html
from collections import Counter, defaultdict
from pathlib import Path

jtl = Path(sys.argv[1] if len(sys.argv) > 1 else "results/results.jtl")
out_dir = Path(sys.argv[2] if len(sys.argv) > 2 else "report_html")
out_dir.mkdir(exist_ok=True)
ROLES = {"1": "Admin", "2": "Facturador", "3": "Auditor", "4": "Cliente", "5": "Consistencia SQL/NoSQL"}
LABEL = re.compile(r"^\[(\d+)\.(\d+)\]\s+(\d+)\.\s+(.*?)\s+→\s+(\d{3})$")

rows = []
with jtl.open(encoding="utf-8", newline="") as f:
    for r in csv.DictReader(f):
        m = LABEL.match(r["label"])
        if not m:
            continue
        rows.append(dict(ts=int(r["timeStamp"]), el=int(r["elapsed"]), label=r["label"], code=r["responseCode"],
                         ok=r["success"].lower() == "true", msg=r.get("failureMessage", ""),
                         grp=m[1], scen=f"{m[1]}.{m[2]}", step=int(m[3]), name=m[4], exp=m[5]))
if not rows:
    sys.exit("No se encontraron muestras con el formato de etiqueta esperado en " + str(jtl))

def pct(vals, p):
    v = sorted(vals); k = max(1, -(-len(v) * p // 100)); return v[int(k) - 1]
def stats(rs):
    el = [x["el"] for x in rs]
    span = (max(x["ts"] + x["el"] for x in rs) - min(x["ts"] for x in rs)) / 1000 or 1
    return dict(n=len(rs), ok=sum(x["ok"] for x in rs), exact=sum(x["code"] == x["exp"] for x in rs),
                avg=sum(el) / len(el), p95=pct(el, 95), tps=len(rs) / span)
e = html.escape
tot = stats(rows)
c5xx = sum(x["code"].startswith("5") for x in rows)
c429 = sum(x["code"] == "429" for x in rows)
cons = [x for x in rows if x["grp"] == "5" and x["step"] >= 2 or "(SQL)" in x["name"] or "(NoSQL)" in x["name"]]
cons_ok = sum(x["ok"] for x in cons)

def card(title, val, sub="", bad=False):
    return f'<div class="card{" bad" if bad else ""}"><div class="t">{e(title)}</div><div class="v">{val}</div><div class="s">{e(sub)}</div></div>'
def tag(ok): return '<span class="ok">OK</span>' if ok else '<span class="ko">FALLA</span>'

cards = "".join([
    card("Tasa de éxito funcional", f'{100*tot["ok"]/tot["n"]:.1f} %', f'{tot["ok"]}/{tot["n"]} peticiones (código + cuerpo)', tot["ok"] != tot["n"]),
    card("Código HTTP exacto", f'{100*tot["exact"]/tot["n"]:.1f} %', f'{tot["exact"]}/{tot["n"]} coinciden con el esperado', tot["exact"] != tot["n"]),
    card("Throughput", f'{tot["tps"]:.2f} TPS', "limitado por las pausas anti rate-limit"),
    card("Latencia media", f'{tot["avg"]:.0f} ms', "sin contar pausas"),
    card("Latencia p95", f'{tot["p95"]:.0f} ms', "nearest-rank"),
    card("Consistencia SQL/NoSQL", f'{cons_ok}/{len(cons)}', "chequeos superados", cons_ok != len(cons)),
    card("HTTP 5xx / 429", f"{c5xx} / {c429}", "meta: 0 / 0", bool(c5xx or c429)),
])

by_exp = defaultdict(list)
for x in rows: by_exp[x["exp"]].append(x)
t_codes = "".join(
    f'<tr><td><b>{c}</b></td><td>{len(rs)}</td><td>{sum(x["code"]==c for x in rs)}</td>'
    f'<td>{100*sum(x["code"]==c for x in rs)/len(rs):.1f} %</td><td>{e(", ".join(f"{k}×{v}" for k,v in sorted(Counter(x["code"] for x in rs).items())))}</td>'
    f'<td>{tag(all(x["code"]==c for x in rs))}</td></tr>' for c, rs in sorted(by_exp.items()))

t_roles = ""
for g in sorted(ROLES):
    rs = [x for x in rows if x["grp"] == g]
    if rs:
        s = stats(rs)
        t_roles += (f'<tr><td>{e(ROLES[g])}</td><td>{s["n"]}</td><td>{100*s["ok"]/s["n"]:.1f} %</td>'
                    f'<td>{s["avg"]:.0f}</td><td>{s["p95"]:.0f}</td><td>{s["tps"]:.2f}</td></tr>')

t_cons = "".join(f'<tr><td>{e(x["scen"])}</td><td>{e(x["name"])}</td><td>{e(x["code"])}</td><td>{tag(x["ok"])}</td>'
                 f'<td class="m">{e(x["msg"][:160])}</td></tr>' for x in cons)
t_all = "".join(f'<tr class="{"" if x["ok"] else "rowko"}"><td>{e(x["scen"])}</td><td>{x["step"]}</td><td>{e(x["name"])}</td>'
                f'<td>{x["exp"]}</td><td>{e(x["code"])}</td><td>{x["el"]}</td><td>{tag(x["ok"])}</td></tr>' for x in rows)

page = f"""<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Resumen Fase 3 · JMeter</title><style>
:root{{--bg:#fff;--fg:#1d2433;--mut:#5b6577;--card:#f3f6fb;--line:#d9dfea;--ok:#177245;--ko:#b3261e}}
@media(prefers-color-scheme:dark){{:root{{--bg:#12151c;--fg:#e6e9f0;--mut:#9aa3b5;--card:#1b2030;--line:#2c3347;--ok:#4cc38a;--ko:#ff7b72}}}}
body{{font:14px/1.45 system-ui,sans-serif;background:var(--bg);color:var(--fg);margin:0;padding:24px;max-width:1200px;margin:auto}}
h1{{font-size:22px}}h2{{font-size:17px;margin-top:32px}}.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px}}.card.bad{{border-color:var(--ko)}}
.t{{color:var(--mut);font-size:12px}}.v{{font-size:24px;font-weight:600}}.s{{color:var(--mut);font-size:12px}}
table{{border-collapse:collapse;width:100%;font-size:13px}}th,td{{border-bottom:1px solid var(--line);padding:6px 8px;text-align:left}}th{{color:var(--mut)}}
.wrap{{overflow-x:auto}}.ok{{color:var(--ok);font-weight:600}}.ko{{color:var(--ko);font-weight:600}}.rowko{{background:rgba(179,38,30,.12)}}.m{{color:var(--mut)}}
</style></head><body>
<h1>Secunitec Corp. · Fase 3 · Resumen JMeter</h1>
<p class="m">Complementa el dashboard nativo (<a href="index.html">index.html</a>). Fuente: {e(jtl.name)}. El TPS está acotado por las pausas que respetan el rate limit del Gateway; la carga extrema se mide con k6.</p>
<div class="grid">{cards}</div>
<h2>Validación exacta de códigos HTTP</h2><div class="wrap"><table><tr><th>Esperado</th><th>Peticiones</th><th>Coinciden</th><th>%</th><th>Códigos observados</th><th>Resultado</th></tr>{t_codes}</table></div>
<h2>Métricas por rol</h2><div class="wrap"><table><tr><th>Rol</th><th>Peticiones</th><th>Éxito funcional</th><th>Media (ms)</th><th>p95 (ms)</th><th>TPS</th></tr>{t_roles}</table></div>
<h2>Consistencia SQL ↔ NoSQL</h2><div class="wrap"><table><tr><th>Escenario</th><th>Chequeo</th><th>HTTP</th><th>Resultado</th><th>Detalle</th></tr>{t_cons}</table></div>
<h2>Detalle de todas las peticiones</h2><div class="wrap"><table><tr><th>Escenario</th><th>Paso</th><th>Petición</th><th>Esperado</th><th>Obtenido</th><th>ms</th><th>Resultado</th></tr>{t_all}</table></div>
</body></html>"""
(out_dir / "resumen_fase3.html").write_text(page, encoding="utf-8")

# Enlace flotante en el dashboard nativo (idempotente).
idx = out_dir / "index.html"
if idx.exists():
    t = idx.read_text(encoding="utf-8")
    if "resumen_fase3.html" not in t and "</body>" in t:
        link = '<a href="resumen_fase3.html" style="position:fixed;right:16px;bottom:16px;z-index:9999;background:#1d4ed8;color:#fff;padding:10px 14px;border-radius:8px;font:14px sans-serif;text-decoration:none">Resumen Fase 3</a>'
        idx.write_text(t.replace("</body>", link + "</body>", 1), encoding="utf-8")
print(f"Resumen: {out_dir/'resumen_fase3.html'} · éxito {100*tot['ok']/tot['n']:.1f} % · TPS {tot['tps']:.2f} · media {tot['avg']:.0f} ms · p95 {tot['p95']:.0f} ms")

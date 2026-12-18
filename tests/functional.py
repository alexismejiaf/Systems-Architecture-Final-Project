"""Verificación local del contrato de facturación con la configuración inicial."""
import base64
import json
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

env = dict(line.split("=", 1) for line in Path(".env").read_text().splitlines()
           if line and not line.startswith("#"))
base = "http://localhost:" + env["GATEWAY_PORT"]
tokens = {}


def check(method, path, expected, role="", body=None):
    headers = {"Content-Type": "application/json"}
    if role:
        headers["Authorization"] = "Bearer " + tokens[role]
    request = Request(base + path, json.dumps(body).encode() if body else None, headers, method=method)
    try:
        response = urlopen(request, timeout=10)
    except HTTPError as error:
        response = error
    with response:
        assert response.status in (expected if isinstance(expected, tuple) else (expected,)), (method, path, role, expected, response.status)
        assert not response.headers.get("Server") and not response.headers.get("X-Powered-By")
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.headers["X-Frame-Options"] == "DENY"
        assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]
        print(method, path, role, response.status)
        if expected == 200 and method != "HEAD":
            return json.load(response)
        return response.status


check("HEAD", "/", 200)
check("POST", "/auth/login", 401, body={"username": "desconocido", "password": "incorrecta"})
for role in ["admin", "auditor", "cliente", "facturador"]:
    key = "TEST_PASS" if role == "facturador" else role.upper() + "_PASS"
    login = {"username": role + "_demo", "password": env[key]}
    tokens[role] = check("POST", "/auth/login", 200, body=login)["access_token"]
    payload = tokens[role].split(".")[1]
    claims = json.loads(base64.urlsafe_b64decode(payload + "=="))
    assert claims["sub"] == login["username"] and claims["role"] == role.capitalize()
    assert claims["tenant_id"] == "HN-01" and claims["exp"] > time.time()
    assert claims["iss"] == env["JWT_ISSUER"] and claims["aud"] == env["JWT_AUDIENCE"]

invoices = "/api/facturas"
tokens["invalid"] = tokens["cliente"] + "x"
check("GET", invoices + "/1", 401)
check("GET", invoices + "/1", 401, "invalid")
check("GET", invoices + "/1", 200, "cliente")
check("GET", invoices + "/2", 403, "cliente")
check("GET", invoices + "/1", 200, "auditor")
check("GET", invoices + "/1", 200, "admin")
for role in ["auditor", "cliente"]:
    check("DELETE", invoices + "/1/anular", 403, role)
check("DELETE", invoices + "/1/anular", 403, "facturador")
body = {"rtn": "08010000000001", "monto_lps": 25000}
admin_invoice = check("POST", invoices, 200, "admin", body)
check("DELETE", invoices + "/" + str(admin_invoice["id"]) + "/anular", 200, "admin")
for role in ["cliente", "auditor"]:
    check("POST", invoices, 403, role, body)
check("POST", invoices, 400, "facturador", {**body, "owner_id": "cliente_demo"})
check("POST", invoices, 400, "facturador", {**body, "monto_lps": -1})
for amount, status in [(25000, 200), (25000.01, 403)]:
    body["monto_lps"] = amount
    invoice = check("POST", invoices, 200, "facturador", body)
    path = invoices + "/" + str(invoice["id"])
    check("DELETE", path + "/anular", status, "facturador")
    if status == 403:
        check("DELETE", path + "/anular", 200, "admin")
    check("DELETE", path + "/anular", 409, "admin")
    assert check("GET", path, 200, "facturador")["anulada"]
for role in ["cliente", "facturador"]:
    check("GET", "/api/auditoria", 403, role)
entries = check("GET", "/api/auditoria", 200, "auditor")
assert any(e["factura_id"] == invoice["id"] and e["opa_decision"] == "DENY"
           and e["opa_reason"] == "monto_supera_limite_facturador" for e in entries)
assert any(e["factura_id"] == invoice["id"] and e["method"] == "POST" and e["status_code"] == 200 for e in entries)
check("GET", "/api/auditoria", 200, "admin")

# Verifica la cuota independiente de login sin depender del inicio de la ventana.
for _ in range(7):
    if check("POST", "/auth/login", (401, 429), body={"username": "desconocido", "password": "incorrecta"}) == 429:
        break
else:
    raise AssertionError("Se esperaba HTTP 429")

# El listado usa la misma cuota que las operaciones anteriores.
time.sleep(int(env["RATE_LIMIT_WINDOW_SECONDS"]) + 1)
mine = check("GET", invoices + "?owner_id=admin_demo", 200, "cliente")
assert mine["total"] == 1 and [row["id"] for row in mine["items"]] == [1]
assert mine["items"][0]["owner_id"] == "cliente_demo"
summary = check("GET", invoices, 200, "admin")
assert summary["total"] >= 2 and len(summary["items"]) == min(10, summary["total"])
assert 0 <= summary["active"] <= summary["total"]
denied = check("GET", "/api/auditoria?page=1&filter=denied", 200, "auditor")
assert all(row["opa_decision"] == "DENY" for row in denied["items"])
assert denied["total"] > 0
check("GET", "/api/auditoria?page=1", 403, "cliente")
check("GET", invoices + "?page=0", 400, "cliente")

# Una lectura en vivo mantiene las restricciones del listado y recibe cambios de otra sesión.
def live(path, role):
    return urlopen(Request(base + path + "?page=1&live=true",
                           headers={"Authorization": "Bearer " + tokens[role]}), timeout=8)


with live(invoices, "cliente") as stream:
    assert json.loads(stream.readline()) == mine
check("GET", "/api/auditoria?page=1&live=true", 403, "cliente")
with live(invoices, "admin") as stream, live("/api/auditoria", "auditor") as audit:
    before = json.loads(stream.readline())
    assert json.loads(audit.readline())["items"][0]["id"]
    created = check("POST", invoices, 200, "facturador", body)
    after = json.loads(stream.readline())
    assert after["total"] == before["total"] + 1
    assert after["items"][0]["id"] == created["id"]
    assert any(e["factura_id"] == created["id"] for e in json.loads(audit.readline())["items"])
    check("DELETE", invoices + "/" + str(created["id"]) + "/anular", 200, "admin")
    assert json.loads(stream.readline())["items"][0]["anulada"]

"""Verificación local del contrato de facturación con la configuración inicial."""
import json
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

invoices = "/api/facturas"
tokens["invalid"] = tokens["cliente"] + "x"
check("GET", invoices + "/1", 401)
check("GET", invoices + "/1", 401, "invalid")
check("GET", invoices + "/1", 200, "cliente")
check("GET", invoices + "/2", 403, "cliente")
check("GET", invoices + "/1", 200, "auditor")
check("DELETE", invoices + "/1/anular", 403, "facturador")
body = {"rtn": "08010000000001", "monto_lps": 25000}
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
assert any(e["opa_reason"] == "monto_supera_limite_facturador" for e in entries)
assert any(e["factura_id"] == invoice["id"] and e["status_code"] == 200 for e in entries)
check("GET", "/api/auditoria", 200, "admin")

# Verifica la cuota independiente de login sin depender del inicio de la ventana.
for _ in range(7):
    if check("POST", "/auth/login", (401, 429), body={"username": "desconocido", "password": "incorrecta"}) == 429:
        break
else:
    raise AssertionError("Se esperaba HTTP 429")

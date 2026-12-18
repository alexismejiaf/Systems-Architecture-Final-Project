"""Pruebas de facturación. Ejecutar desde la raíz con python3 tests/functional.py."""
import base64
import json
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

tokens = {}
passed = 0
invoices = "/api/facturas"
audit = "/api/auditoria"


def success(description):
    global passed
    passed += 1
    print(f"  [OK {passed:02}] {description}")


def verify(condition, description):
    if not condition:
        raise AssertionError(description)
    success(description)


def check(description, method, path, expected, role="", body=None, *, stream=False):
    headers = {"Content-Type": "application/json"}
    if role:
        headers["Authorization"] = "Bearer " + tokens[role]
    actor = role.capitalize() if role else "Sin sesión"
    codes = expected if isinstance(expected, tuple) else (expected,)
    expected_text = " o ".join(map(str, codes))
    print(f"  {actor} · {method} {path} · HTTP esperado {expected_text}", flush=True)
    request = Request(base + path, json.dumps(body).encode() if body else None, headers, method=method)
    try:
        response = urlopen(request, timeout=8 if stream else 10)
    except HTTPError as error:
        response = error
    try:
        if response.status not in codes:
            hint = ""
            if response.status == 429:
                hint = f" Espera {env['RATE_LIMIT_WINDOW_SECONDS']} segundos sin realizar solicitudes antes de repetir."
            raise AssertionError(f"{description}. Se esperaba HTTP {expected_text} y se recibió {response.status}.{hint}")
        for name in ("Server", "X-Powered-By"):
            if name in response.headers:
                raise AssertionError(f"La respuesta expone la cabecera {name}.")
        for name, value in (("X-Content-Type-Options", "nosniff"), ("X-Frame-Options", "DENY")):
            if response.headers.get(name) != value:
                raise AssertionError(f"Se esperaba {name} con valor {value}.")
        if "frame-ancestors 'none'" not in response.headers.get("Content-Security-Policy", ""):
            raise AssertionError("Falta la directiva CSP frame-ancestors 'none'.")
        if stream and response.headers.get_content_type() != "application/x-ndjson":
            raise AssertionError("La conexión en vivo debe entregar NDJSON.")
        result = json.load(response) if not stream and expected == 200 and method != "HEAD" else response.status
        success(f"{description} · HTTP recibido {response.status}")
    except Exception:
        response.close()
        raise
    if stream:
        return response
    response.close()
    return result


def live(path, role):
    return check("Abrir la conexión en vivo", "GET", path + "?page=1&live=true", 200, role, stream=True)


def update(stream, description):
    print(f"  Esperando {description}…", flush=True)
    line = stream.readline()
    if not line:
        raise AssertionError(f"Se cerró la conexión antes de recibir {description}.")
    return json.loads(line)


def run():
    print("\n1. Gateway, cabeceras de seguridad e inicio de sesión")
    check("Ocultar Server y X-Powered-By y verificar nosniff, DENY y CSP", "HEAD", "/", 200)
    invalid = {"username": "desconocido", "password": "incorrecta"}
    check("Rechazar credenciales incorrectas", "POST", "/auth/login", 401, body=invalid)
    for role in ["admin", "auditor", "cliente", "facturador"]:
        key = "TEST_PASS" if role == "facturador" else role.upper() + "_PASS"
        login = {"username": role + "_demo", "password": env[key]}
        response = check(f"Iniciar sesión como {role}", "POST", "/auth/login", 200, body=login)
        tokens[role] = response["access_token"]
        payload = tokens[role].split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(payload + "=="))
        verify(claims["sub"] == login["username"] and claims["role"] == role.capitalize(),
               f"El JWT identifica a {login['username']} con el rol {role.capitalize()}")
        verify(claims["tenant_id"] == "HN-01" and claims["exp"] > time.time()
               and claims["iss"] == env["JWT_ISSUER"] and claims["aud"] == env["JWT_AUDIENCE"],
               "El JWT está vigente y corresponde a HN-01, al emisor y a la audiencia configurados")

    print("\n2. Autenticación JWT y permisos de consulta")
    tokens["token manipulado"] = tokens["cliente"] + "x"
    check("Bloquear la consulta sin JWT", "GET", invoices + "/1", 401)
    check("Bloquear la consulta con firma inválida", "GET", invoices + "/1", 401, "token manipulado")
    check("Consultar la factura propia", "GET", invoices + "/1", 200, "cliente")
    check("Impedir el acceso a una factura ajena (BOLA)", "GET", invoices + "/2", 403, "cliente")
    for role in ["auditor", "admin"]:
        check("Consultar la factura del cliente", "GET", invoices + "/1", 200, role)

    print("\n3. Emisión, anulación y validación de datos")
    for role in ["auditor", "cliente", "facturador"]:
        check("Impedir la anulación de la factura del cliente", "DELETE", invoices + "/1/anular", 403, role)
    body = {"rtn": "08010000000001", "monto_lps": 25000}
    admin_invoice = check("Emitir una factura como administrador", "POST", invoices, 200, "admin", body)
    check("Anular la factura recién emitida", "DELETE", f"{invoices}/{admin_invoice['id']}/anular", 200, "admin")
    for role in ["cliente", "auditor"]:
        check("Rechazar la emisión por un rol sin permiso", "POST", invoices, 403, role, body)
    check("Rechazar un propietario impuesto en la solicitud", "POST", invoices, 400, "facturador",
          {**body, "owner_id": "cliente_demo"})
    check("Rechazar un monto negativo", "POST", invoices, 400, "facturador", {**body, "monto_lps": -1})

    print("\n4. Límite de anulación del Facturador y persistencia del estado")
    for amount, status in [(25000, 200), (25000.01, 403)]:
        body["monto_lps"] = amount
        invoice = check(f"Emitir factura por L {amount:,.2f}", "POST", invoices, 200, "facturador", body)
        path = f"{invoices}/{invoice['id']}"
        reason = "Permitir la anulación en el límite exacto" if status == 200 else "Denegar por exceder el límite en L 0.01"
        check(reason, "DELETE", path + "/anular", status, "facturador")
        if status == 403:
            check("Permitir al administrador anular el monto superior", "DELETE", path + "/anular", 200, "admin")
        check("Impedir una segunda anulación", "DELETE", path + "/anular", 409, "admin")
        saved = check("Consultar el estado guardado", "GET", path, 200, "facturador")
        verify(saved["anulada"], f"La factura #{invoice['id']} figura como anulada")

    print("\n5. Auditoría de operaciones y decisiones OPA")
    for role in ["cliente", "facturador"]:
        check("Bloquear el acceso a la bitácora", "GET", audit, 403, role)
    entries = check("Leer la bitácora como auditor", "GET", audit, 200, "auditor")
    related = [e for e in entries if e["factura_id"] == invoice["id"]]
    verify(any(e["opa_decision"] == "DENY" and e["opa_reason"] == "monto_supera_limite_facturador"
               for e in related), "La bitácora registra DENY por exceder L 25,000")
    verify(any(e["method"] == "POST" and e["status_code"] == 200 for e in related),
           "La bitácora registra la emisión de esa misma factura")
    check("Leer la bitácora como administrador", "GET", audit, 200, "admin")

    print("\n6. Límite de solicitudes de inicio de sesión")
    for attempt in range(1, 8):
        code = check(f"Intento {attempt} con credenciales inválidas", "POST", "/auth/login", (401, 429), body=invalid)
        if code == 429:
            break
    verify(code == 429, "El gateway aplica la cuota de acceso con HTTP 429")
    wait = int(env["RATE_LIMIT_WINDOW_SECONDS"]) + 1
    print(f"  Esperando {wait} segundos para renovar la cuota…", flush=True)
    time.sleep(wait)

    print("\n7. Visibilidad, paginación y filtros")
    mine = check("Solicitar un propietario distinto como cliente", "GET", invoices + "?owner_id=admin_demo", 200, "cliente")
    verify(mine["total"] == 1 and [row["id"] for row in mine["items"]] == [1]
           and mine["items"][0]["owner_id"] == "cliente_demo",
           "Con los datos iniciales, el cliente solo recibe su factura #1")
    summary = check("Consultar el listado general", "GET", invoices, 200, "admin")
    verify(summary["total"] >= 2 and len(summary["items"]) == min(10, summary["total"])
           and 0 <= summary["active"] <= summary["total"], "Los contadores y la primera página son coherentes")
    denied = check("Filtrar eventos denegados", "GET", audit + "?page=1&filter=denied", 200, "auditor")
    verify(denied["total"] > 0 and denied["items"] and all(row["opa_decision"] == "DENY" for row in denied["items"]),
           "El filtro devuelve únicamente eventos DENY")
    check("Restringir también la auditoría paginada", "GET", audit + "?page=1", 403, "cliente")
    check("Rechazar la página cero", "GET", invoices + "?page=0", 400, "cliente")

    print("\n8. Actualizaciones en vivo entre sesiones")
    with live(invoices, "cliente") as stream:
        verify(update(stream, "el listado del cliente") == mine, "La conexión conserva los permisos del cliente")
    check("Bloquear la auditoría en vivo para clientes", "GET", audit + "?page=1&live=true", 403, "cliente")
    with live(invoices, "admin") as stream, live(audit, "auditor") as history:
        before = update(stream, "el total inicial")
        verify(update(history, "la bitácora inicial")["items"][0]["id"], "La bitácora incluye identificadores de evento")
        created = check("Emitir desde la sesión del facturador", "POST", invoices, 200, "facturador", body)
        after = update(stream, "la nueva factura")
        verify(after["total"] == before["total"] + 1 and after["items"][0]["id"] == created["id"],
               "El administrador recibe la nueva factura y el total aumenta en uno")
        events = update(history, "el evento de emisión")["items"]
        verify(any(e["factura_id"] == created["id"] for e in events), "El auditor recibe el evento de la misma factura")
        check("Anular desde la sesión del administrador", "DELETE", f"{invoices}/{created['id']}/anular", 200, "admin")
        last = update(stream, "la anulación")["items"][0]
        verify(last["id"] == created["id"] and last["anulada"], "La tabla muestra la factura anulada sin recargar")


if __name__ == "__main__":
    started = time.monotonic()
    print("Secunitec · Pruebas funcionales de la fase 2")
    print("Esta prueba emite y anula cuatro facturas. Evita otras operaciones durante la ejecución.")
    try:
        env = dict(line.split("=", 1) for line in Path(".env").read_text().splitlines()
                   if line and not line.startswith("#"))
        base = "http://localhost:" + env["GATEWAY_PORT"]
        run()
    except (AssertionError, KeyError, IndexError, ValueError, OSError) as error:
        print(f"\n[FALLO] {error}")
        print(f"{passed} verificaciones correctas. La ejecución se detuvo en el primer fallo.")
        raise SystemExit(1)
    print(f"\n[ÉXITO] {passed} verificaciones correctas en 8 secciones · {time.monotonic() - started:.1f} s")

import React, {useState} from "react";
import {createRoot} from "react-dom/client";

const messages = {
  400: "Revisa el RTN y el monto de la factura.",
  401: "Credenciales incorrectas o sesión vencida.",
  403: "Acceso denegado por la política de autorización.",
  404: "No se encontró la factura.",
  409: "La factura ya está anulada.",
  429: "Demasiadas solicitudes. Espera unos segundos antes de reintentar."
};

function Panel({gateway}) {
  const [session, setSession] = useState(null);
  const [id, setId] = useState("1");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);

  async function request(path, method = "GET", body) {
    setBusy(true);
    const headers = {};
    if (session) headers.Authorization = "Bearer " + session.token;
    if (body) headers["Content-Type"] = "application/json";
    try {
      const response = await fetch(gateway + path, {method, headers, body: JSON.stringify(body)});
      const status = response.status;
      let data;
      if (status === 401) setSession(null);
      if (response.ok) {
        const json = await response.json();
        if (path === "/auth/login") setSession({name: body.username, token: json.access_token});
        else {
          data = json;
          if (json.id) setId(String(json.id));
        }
      }
      setResult({status, data, trace: response.headers.get("X-Trace-Id"),
        message: response.ok ? "Operación completada" : messages[status] || "Servicio no disponible."});
    } catch {
      setResult({message: "No se pudo confirmar el resultado. Verifica la conexión y consulta antes de repetir."});
    } finally {
      setBusy(false);
    }
  }

  return <>
    <header><strong>Secunitec <span>/ Facturación</span></strong>
      {session && <button disabled={busy} onClick={() => {setSession(null); setResult(null); setId("1")}}>Cerrar sesión</button>}
    </header>
    {!session ? <form className="login" onSubmit={e => {
      e.preventDefault();
      request("/auth/login", "POST", Object.fromEntries(new FormData(e.currentTarget)));
    }}>
      <h1>Acceso al panel</h1>
      <label>Usuario<input name="username" required autoComplete="username"/></label>
      <label>Contraseña<input name="password" required type="password" autoComplete="current-password"/></label>
      <button disabled={busy}>Iniciar sesión</button>
    </form> : <>
      <h1>Facturas</h1><p>Sesión de {session.name}</p>
      <div className="grid">
        <form onSubmit={e => {
          e.preventDefault();
          const {rtn, amount} = e.currentTarget.elements;
          request("/api/facturas", "POST", {rtn:rtn.value, monto_lps:Number(amount.value)});
        }}>
          <h2>Nueva factura</h2>
          <label>RTN registrado<input name="rtn" inputMode="numeric" pattern="[0-9]{14}" defaultValue="08010000000001" required/></label>
          <label>Monto en lempiras<input name="amount" type="number" min="0.01" step="0.01" required/></label>
          <button disabled={busy}>Emitir factura</button>
        </form>
        <form onSubmit={e => {
          e.preventDefault();
          if (e.nativeEvent.submitter?.value === "cancel") {
            if (confirm("¿Anular la factura " + id + "?")) request("/api/facturas/"+id+"/anular", "DELETE");
          } else request("/api/facturas/"+id);
        }}>
          <h2>Gestión de facturas</h2>
          <label>Número de factura<input type="number" min="1" value={id} onChange={e=>setId(e.target.value)} required/></label>
          <button disabled={busy}>Consultar</button>
          <button disabled={busy} value="cancel" className="danger">Anular</button>
          <button disabled={busy} type="button" onClick={()=>request("/api/auditoria")}>Ver auditoría</button>
        </form>
      </div>
    </>}
    <div role="status" aria-live="polite">
      {busy ? "Procesando…" : result && <section className={result.status===200 ? "ok" : "error"}>
        <strong>{result.status && "HTTP " + result.status + " · "}{result.message}</strong>
        {result.trace && <small>Traza {result.trace}</small>}
        {result.data && <pre>{JSON.stringify(result.data, null, 2)}</pre>}
      </section>}
    </div>
  </>;
}

const root = createRoot(document.getElementById("root"));
fetch("/config").then(r=>r.json()).then(config=>root.render(<Panel {...config}/>))
  .catch(()=>root.render("Configuración no disponible."));

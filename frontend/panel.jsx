import React, {useEffect, useState} from "react";
import {createRoot} from "react-dom/client";

const messages = {
  400: "Revisa el RTN y el monto de la factura.",
  401: "Credenciales incorrectas o sesión vencida.",
  403: "Acceso denegado por la política de autorización.",
  404: "No se encontró la factura.",
  409: "La factura ya está anulada.",
  429: "Demasiadas solicitudes. Espera unos segundos antes de reintentar."
};

function BillingArt() {
  return <aside className="col-md-5 d-none d-md-block" aria-hidden="true">
    <svg className="receipt" viewBox="0 0 300 230" fill="none">
      <circle className="orbit" cx="150" cy="115" r="108" stroke="#ffffff40" strokeDasharray="4 6"/>
      <circle cx="150" cy="115" r="87" fill="#ffffff12"/>
      <rect x="87" y="32" width="132" height="175" rx="14" fill="#59dfcc" transform="rotate(12 153 120)"/>
      <g transform="rotate(-8 144 114)">
        <rect x="77" y="22" width="134" height="178" rx="14" fill="white"/>
        <path stroke="#4942bd" strokeWidth="9" strokeLinecap="round" d="M101 49h47M101 165h38"/>
        <path stroke="#c6cff1" strokeWidth="6" strokeLinecap="round" d="M101 68h55M101 97h39m27 0h16M101 115h28m38 0h16M101 133h47m19 0h16"/>
      </g>
      <g className="seal"><circle cx="208" cy="164" r="37" fill="#ffcc65"/>
      <path d="m192 164 11 11 21-23" stroke="#27265f" strokeWidth="7" strokeLinecap="round" strokeLinejoin="round"/></g>
      <path className="spark" fill="#ffcc65" d="m46 65 4 12 12 4-12 4-4 12-4-12-12-4 12-4z"/>
      <path fill="#81f6db" d="m251 35 3 10 10 3-10 3-3 10-3-10-10-3 10-3z"/>
    </svg>
    <h2>Facturación</h2>
    <p>Emite y consulta facturas y revisa el historial de operaciones.</p>
  </aside>;
}

function Credentials() {
  const [visible, setVisible] = useState(false);
  return <>
    <label htmlFor="username">Usuario</label>
    <div className="field">
      <svg aria-hidden="true" viewBox="0 0 24 24">
        <circle cx="12" cy="8" r="4"/><path d="M4 21a8 7 0 0 1 16 0"/>
      </svg>
      <input className="form-control" id="username" name="username" placeholder="Tu usuario" required autoComplete="username"/>
    </div>
    <label htmlFor="password">Contraseña</label>
    <div className="field">
      <svg aria-hidden="true" viewBox="0 0 24 24">
        <rect x="4" y="10" width="16" height="12" rx="3"/><path d="M7 10V7a5 5 0 0 1 10 0v3M12 15v2"/>
      </svg>
      <input className="form-control" id="password" name="password" placeholder="Tu contraseña" required
        type={visible ? "text" : "password"} autoComplete="current-password"/>
      <button type="button" className="btn eye" aria-label={visible ? "Ocultar contraseña" : "Mostrar contraseña"}
        onClick={() => setVisible(!visible)}>
        <svg aria-hidden="true" viewBox="0 0 24 24">
          <path d="M2 12Q12 -3 22 12Q12 27 2 12Z"/><circle cx="12" cy="12" r="3"/>
          {visible && <path d="M3 3L21 21"/>}
        </svg>
      </button>
    </div>
  </>;
}

function InvoiceTable({invoice}) {
  return <div className="records" role="region" aria-label="Detalle de factura" tabIndex={0}>
    <table aria-label="Factura">
      <thead><tr><th>Factura</th><th>Estado</th><th>Monto (L)</th><th>RTN</th><th>Propietario</th><th>Tenant</th></tr></thead>
      <tbody><tr>
        <td data-label="Factura"><span>#{invoice.id}</span></td>
        <td data-label="Estado"><span><span className={invoice.anulada ? "badge warning" : "badge success"}>{invoice.anulada ? "Anulada" : "Vigente"}</span></span></td>
        <td data-label="Monto (L)"><span>{invoice.monto_lps.toLocaleString("es-HN", {minimumFractionDigits:2, maximumFractionDigits:2})}</span></td>
        <td data-label="RTN"><span>{invoice.rtn}</span></td><td data-label="Propietario"><span>{invoice.owner_id}</span></td><td data-label="Tenant"><span>{invoice.tenant_id}</span></td>
      </tr></tbody>
    </table>
  </div>;
}

function InvoiceList({rows, open, busy, personal}) {
  if (!rows.length) return <p>Aún no hay facturas para mostrar.</p>;
  return <div className="records invoices">
    <table aria-label={personal ? "Mis facturas" : "Listado de facturas"}>
      <thead><tr><th>Factura</th><th>Fecha</th>{!personal && <th>Propietario</th>}<th>RTN</th><th>Estado</th><th className="text-end">Monto (L)</th></tr></thead>
      <tbody>{rows.map(row => <tr key={row.id}>
        <td data-label="Factura"><button className="invoice-link" disabled={busy} aria-label={"Consultar factura " + row.id}
          onClick={()=>open(row.id)}>#{row.id}</button></td>
        <td data-label="Fecha">{new Date(row.created_at).toLocaleDateString("es-HN")}</td>
        {!personal && <td data-label="Propietario">{row.owner_id}</td>}
        <td data-label="RTN">{row.rtn}</td>
        <td data-label="Estado"><span className={row.anulada ? "badge warning" : "badge success"}>{row.anulada ? "Anulada" : "Vigente"}</span></td>
        <td data-label="Monto (L)" className="text-end fw-bold">{row.monto_lps.toLocaleString("es-HN",{minimumFractionDigits:2,maximumFractionDigits:2})}</td>
      </tr>)}</tbody>
    </table>
  </div>;
}

function AuditTable({rows}) {
  return <>
    {rows.length ? <div className="records" role="region" aria-label="Eventos de auditoría" tabIndex={0}>
      <table aria-label="Registro de operaciones">
        <thead><tr><th>Hora UTC</th><th>HTTP</th><th>Solicitud y traza</th><th>Usuario y rol</th><th>Política OPA</th></tr></thead>
        <tbody>{rows.map(event => {
          const time = new Date(event.timestamp).toISOString();
          const status = event.status_code;
          return <tr key={event.id}>
            <td data-label="Hora UTC"><span><time dateTime={time}>{time.slice(11,19)}<small>{time.slice(0,10)}</small></time></span></td>
            <td data-label="HTTP"><span><span className={status >= 500 ? "badge failure" : status >= 400 ? "badge warning" : "badge success"}>{status}</span></span></td>
            <td data-label="Solicitud y traza"><span><b>{event.method}</b> {event.endpoint}{event.method === "POST" && event.factura_id && <b> · #{event.factura_id}</b>}<small><code>{event.trace_id}</code></small></span></td>
            <td data-label="Usuario y rol"><span>{event.user_sub}<small>{event.role}</small></span></td>
            <td data-label="Política OPA"><span><b className={event.opa_decision === "DENY" ? "failure" : ""}>{event.opa_decision}</b>
              <small>{event.opa_reason.replaceAll("_", " ")}</small></span></td>
          </tr>;
        })}</tbody>
      </table>
    </div> : <p role="status">No hay eventos para este filtro.</p>}
  </>;
}

function useLivePage(gateway, token, path, onError) {
  const [data, setData] = useState(null);
  const [retrying, setRetrying] = useState(false);
  useEffect(() => {
    setData(null);
    setRetrying(false);
    if (!token || !path) return;
    const controller = new AbortController();
    const {signal} = controller;
    let retry;
    async function connect() {
      try {
        const response = await fetch(gateway + path + "&live=true", {
          headers:{Authorization:"Bearer " + token}, signal
        });
        if (signal.aborted) return;
        if (!response.ok) {
          if (response.status === 401 || response.status === 403) {
            setData(null);
            onError(response.status);
            return;
          }
          if (response.status === 429) onError(429);
          throw new Error();
        }
        const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
        let pending = "";
        while (!signal.aborted) {
          const {value, done} = await reader.read();
          if (done || signal.aborted) break;
          const lines = (pending + value).split("\n");
          pending = lines.pop();
          for (const line of lines) {
            if (line.trim()) setData(JSON.parse(line));
          }
          setRetrying(false);
        }
      } catch {
        if (signal.aborted) return;
      }
      if (!signal.aborted) {
        setRetrying(true);
        retry = setTimeout(connect, 10000);
      }
    }
    connect();
    return () => { clearTimeout(retry); controller.abort(); };
  }, [gateway, token, path]);
  return {data, retrying};
}

function Panel({gateway}) {
  const [session, setSession] = useState(null);
  const [id, setId] = useState("1");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);
  const [page, setPage] = useState(1);
  const [filter, setFilter] = useState(null);
  const personal = session?.role === "Cliente";
  const canIssue = ["Admin","Facturador"].includes(session?.role);
  const canAudit = ["Admin","Auditor"].includes(session?.role);
  const auditing = filter !== null;
  const [auditPage, setAuditPage] = useState(1);
  const invoices = useLivePage(gateway, session?.token, "/api/facturas?page=" + page, showError);
  const history = useLivePage(gateway, session?.token, auditing ?
    "/api/auditoria?page=" + auditPage + "&filter=" + filter : null, showError);
  const list = invoices.data;
  const current = auditing ? history.data : list;
  const currentPage = auditing ? auditPage : page;
  const changePage = auditing ? setAuditPage : setPage;

  function logout() {
    setSession(null);
    setPage(1);
    setFilter(null);
    setAuditPage(1);
    setId("1");
    setResult(null);
  }

  function showError(status, trace) {
    if (status === 401) logout();
    setResult({status, trace, message:messages[status] || "No se pudo confirmar el resultado. Verifica la conexión."});
  }

  async function request(path, method = "GET", body) {
    setBusy(true);
    const headers = {};
    if (session) headers.Authorization = "Bearer " + session.token;
    if (body) headers["Content-Type"] = "application/json";
    try {
      const response = await fetch(gateway + path, {method, headers, body:JSON.stringify(body)});
      const trace = response.headers.get("X-Trace-Id")?.split(",")[0];
      if (!response.ok) return showError(response.status, trace);
      const data = await response.json();
      if (path === "/auth/login") {
        setSession({name:body.username, role:data.role, token:data.access_token});
        setResult(null);
      } else {
        setId(String(data.id));
        if (method === "POST" && !auditing) setPage(1);
        const message = method === "GET" ? "Factura #" + data.id : method === "POST" ? "Factura emitida" : "Factura anulada";
        setResult({status:response.status, trace, data, message});
      }
    } catch {
      showError();
    } finally {
      setBusy(false);
    }
  }

  return <>
    <header className="d-flex align-items-center justify-content-between"><strong>
      <svg aria-hidden="true" viewBox="0 0 32 36" width="32" height="36">
        <path fill="#5742da" d="M16 1 31 6v11q0 11-15 18Q1 28 1 17V6z"/>
        <path fill="none" stroke="white" strokeWidth="3.5" d="m9 16 5 5 9-10"/>
      </svg>
      Secunitec <span>Facturación</span></strong>
      {session && <button className="btn btn-primary" disabled={busy} onClick={logout}>Cerrar sesión</button>}
    </header>
    {!session ? <div className="login row g-0"><BillingArt/><form className="col-md-7" onSubmit={e => {
      e.preventDefault();
      request("/auth/login", "POST", Object.fromEntries(new FormData(e.currentTarget)));
    }}>
      <h1>Acceso al panel</h1>
      <p>Ingresa tus credenciales de Secunitec.</p>
      <Credentials/>
      <button className="btn btn-primary" disabled={busy}>Iniciar sesión <span aria-hidden="true">→</span></button>
    </form></div> : <>
      <h1>{personal ? "Mis facturas" : "Facturas"}</h1><p>{session.name} · {session.role}</p>
      {list && <dl className="totals">
        <div><dt>Total de facturas</dt><dd>{list.total}</dd></div>
        <div><dt>Vigentes</dt><dd>{list.active}</dd></div>
        <div><dt>Anuladas</dt><dd>{list.total-list.active}</dd></div>
      </dl>}
      {canIssue &&
      <div className="workspace">
        <div><form className="issue" onSubmit={e => {
          e.preventDefault();
          const {rtn, amount} = e.currentTarget.elements;
          request("/api/facturas", "POST", {rtn:rtn.value, monto_lps:Number(amount.value)});
        }}>
          <h2><span aria-hidden="true">+</span>Nueva factura</h2>
          <label>RTN registrado<input className="form-control" name="rtn" inputMode="numeric" pattern="[0-9]{14}" defaultValue="08010000000001" required/></label>
          <label>Monto en lempiras<input className="form-control" name="amount" type="number" min="0.01" step="0.01" required/></label>
          <button className="btn btn-primary" disabled={busy}>Emitir factura</button>
        </form></div>
        <div><form onSubmit={e => {
          e.preventDefault();
          if (e.nativeEvent.submitter?.value === "cancel") {
            if (confirm("¿Anular la factura " + id + "?")) request("/api/facturas/"+id+"/anular", "DELETE");
          } else request("/api/facturas/"+id);
        }}>
          <h2><svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4">
            <circle cx="10" cy="10" r="6.5"/><path d="m15 15 6 6"/>
          </svg>Gestión de facturas</h2>
          <label>Número de factura<input className="form-control" type="number" min="1" value={id} onChange={e=>setId(e.target.value)} required/></label>
          <button className="btn btn-primary" disabled={busy}>Consultar</button>
          <button className="btn btn-outline-danger" disabled={busy} value="cancel">Anular</button>

        </form></div>
      </div>}
    </>}
    <div role="status" aria-live="polite">
      {busy ? <div className="d-flex align-items-center gap-2"><span aria-hidden="true" className="spinner-border spinner-border-sm"/>Procesando…</div> : result && <section className={result.status >= 200 && result.status < 300 ? "alert alert-success" : "alert alert-danger"}>
        <strong>{result.status && "HTTP " + result.status + " · "}{result.message}</strong>
        {result.trace && <small>Traza {result.trace}</small>}
      </section>}
    </div>
    {result?.data && <section className="response">
      <InvoiceTable invoice={result.data}/>
      <details><summary>Respuesta JSON</summary><pre tabIndex={0}>{JSON.stringify(result.data, null, 2)}</pre></details>
    </section>}
    {session && <section className="response" aria-busy={busy}>
      <div className="toolbar">
        <h2>{auditing ? "Eventos de auditoría" : personal ? "Historial de facturas" : "Listado de facturas"}</h2>
        <div className="actions">
          <span className="sync">{invoices.retrying || history.retrying ? "Reconectando…" : current ? "En vivo" : "Conectando…"}</span>
          {canAudit && <button className="btn audit" disabled={busy} onClick={()=>{
            setFilter(auditing ? null : "all");
            setAuditPage(1);
            setResult(null);
          }}>{auditing ? "Volver a facturas" : "Ver auditoría"}</button>}
        </div>
      </div>
      {auditing && <div className="toolbar">
        <strong>{current && current.total.toLocaleString("es-HN") + " eventos"}</strong>
        <select className="form-control w-auto" aria-label="Filtrar eventos" disabled={busy} value={filter}
          onChange={e=>{setFilter(e.target.value); setAuditPage(1);}}>
          <option value="all">Todos los eventos</option>
          <option value="errors">HTTP 4xx y 5xx</option>
          <option value="denied">Denegados por OPA</option>
        </select>
      </div>}
      {current && (auditing ? <AuditTable rows={current.items}/> : <InvoiceList rows={current.items} busy={busy} personal={personal}
        open={number=>request("/api/facturas/"+number)}/>)}
      {current?.total > 10 && <nav className="toolbar" aria-label="Paginación">
        <span aria-live="polite">Página {currentPage} de {Math.ceil(current.total/10)}</span>
        <div className="actions">
          <button className="btn audit" disabled={busy || currentPage===1} onClick={()=>changePage(currentPage-1)}>Anterior</button>
          <button className="btn audit" disabled={busy || currentPage*10>=current.total} onClick={()=>changePage(currentPage+1)}>Siguiente</button>
        </div>
      </nav>}
      {auditing && current && <details><summary>Respuesta JSON de esta página</summary><pre tabIndex={0}>{JSON.stringify(current.items,null,2)}</pre></details>}
    </section>}
  </>;
}

const root = createRoot(document.getElementById("root"));
fetch("/config").then(r=>r.json()).then(config=>root.render(<Panel {...config}/>))
  .catch(()=>root.render("Configuración no disponible."));

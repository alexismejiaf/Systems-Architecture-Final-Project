# Secunitec · Facturación y auditoría

Proyecto de Arquitectura de Sistemas Informáticos (CS74101) · UNITEC

### 1. Descargar

Usa una terminal de macOS, Linux o WSL con Git, OpenSSL y Docker Compose. Inicia Docker.

```sh
git clone https://github.com/alexismejiaf/Systems-Architecture-Final-Project.git
cd Systems-Architecture-Final-Project
git switch feature/fase4-waf  # si la rama ya está publicada; el ZIP ya la trae activa
```

Si ya tienes el repositorio principal clonado, importa el archivo Git `fase4-waf.bundle` entregado por separado (ajusta la ruta a donde lo descargaste):

```sh
git fetch /ruta/fase4-waf.bundle feature/fase4-waf
git switch -c feature/fase4-waf FETCH_HEAD
git push -u origin feature/fase4-waf
```

El último comando publica solo la rama nueva, si tienes permisos en el remoto. No hagas merge ni push de `main` como parte de esta entrega. Si estás usando el ZIP completo, la rama ya está creada y activa; puedes hacer el push directamente desde esa carpeta.

### 2. Generar las credenciales

Ejecuta este comando solo la primera vez. Conserva el archivo `.env` en privado.

```sh
sh init-env.sh
```

### 3. Iniciar

```sh
docker compose up --build -d
docker compose ps
```

Espera a que los ocho servicios indiquen `healthy`.

**Solo si ya tenías datos de la versión inicial**, ejecuta una vez este comando con PostgreSQL activo para habilitar la cola de auditoría sin borrar facturas.

```sh
docker compose exec -T sql psql -U postgres -d billing -v ON_ERROR_STOP=1 < db/outbox.sql
```

### 4. Entrar al panel

Abre [localhost:3000](http://localhost:3000). Busca en `.env` la contraseña del usuario que quieras probar.

| Usuario | Variable de contraseña |
| --- | --- |
| `facturador_demo` | `TEST_PASS` |
| `cliente_demo` | `CLIENTE_PASS` |
| `auditor_demo` | `AUDITOR_PASS` |
| `admin_demo` | `ADMIN_PASS` |

### 5. Probar

- Con `facturador_demo`, conserva el RTN precargado, escribe `12500` y pulsa **Emitir factura**. Usa el número generado para consultarla o anularla.
- Con `cliente_demo`, consulta la factura 1. La factura 2 debe devolver **403**.
- Con `auditor_demo`, pulsa **Ver auditoría**.

Si aparece **429**, espera 10 segundos. El WAF escucha en [localhost:8080](http://localhost:8080) y reenvía al Gateway interno.

### 6. Pruebas de carga y seguridad (JMeter y k6)

<<<<<<< HEAD
Ejecuta las pruebas **desde la raíz del repo**, con los ocho servicios en `healthy`. Corre una a la vez: el límite del gateway es por IP, así que k6, JMeter y las pruebas del WAF no deben coincidir. Espera 10 segundos entre una prueba y otra.

Requisitos: [Apache JMeter](https://jmeter.apache.org/) 5.6 o superior y [Grafana k6](https://grafana.com/docs/k6/latest/set-up/install-k6/) en el `PATH`. Python 3 solo es necesario para el resumen opcional de JMeter; también es requisito para las pruebas automatizadas de la Fase 4.
=======
Ejecuta las pruebas **desde la raíz del repo**, con los siete servicios en `healthy`. Corre una a la vez: el límite del gateway es por IP, así que k6 y JMeter no deben coincidir. Espera 10 segundos entre una prueba y otra.

Requisitos: [Apache JMeter](https://jmeter.apache.org/) 5.6 o superior y [Grafana k6](https://grafana.com/docs/k6/latest/set-up/install-k6/) en el `PATH`. Python 3 solo es necesario para el resumen opcional de JMeter.
>>>>>>> origin/main

**JMeter (flujo E2E con estado, 401/403 y consistencia SQL/NoSQL)**

Elige una de las dos opciones. Las contraseñas se leen de `.env`; no hay que escribirlas.

```sh
sh tests/jmeter/run.sh                # con Python 3: dashboard + resumen_fase3.html
sh tests/jmeter/run_sin_resumen.sh    # sin Python 3: solo el dashboard nativo
```

Dura unos 2 minutos. Abre `tests/jmeter/report_html/index.html`; con la primera opción también `tests/jmeter/report_html/resumen_fase3.html`. Los resultados crudos quedan en `tests/jmeter/results/results.jtl`. Cada corrida borra el reporte anterior.

**k6 (spike y rate limiting sobre `/auth/login`)**

```sh
export TEST_PASS=$(grep '^TEST_PASS=' .env | cut -d= -f2-)
k6 run tests/k6/stress_rate_limit.js
```

Dura unos 3 minutos y medio. Muestra una tabla por fase (línea base, spike y recuperación) y guarda el detalle en `tests/k6/results/k6_summary.json`. La carpeta `tests/k6/results/` viene en el repo; si no existe, créala con `mkdir -p tests/k6/results`. Si algún threshold falla, k6 termina con código 99. Repite el `export` si abres otra terminal.

**Monitoreo de contenedores (Método USE)**

Para capturar CPU y memoria de los contenedores mientras corre una prueba, antepón el script de captura:

```sh
sh tests/docker_stats.sh k6 -- k6 run tests/k6/stress_rate_limit.js
sh tests/docker_stats.sh jmeter -- sh tests/jmeter/run.sh
```

Los CSV quedan en `docs/docker_stats/`.

### 7. Pruebas del WAF (ModSecurity y OWASP CRS)

El servicio `waf` inspecciona las solicitudes HTTP antes de llegar al gateway. Utiliza ModSecurity y OWASP CRS 4.25.2, con el motor en `On`, nivel de paranoia 1 y umbral de anomalías de entrada de 5.

**Pruebas automatizadas y comparación de rendimiento**

Requisito: Python 3.9 o superior. Ejecuta desde la raíz del repo, con los ocho servicios en `healthy` y sin otras pruebas de carga activas.

```sh
python3 tests/waf/compare.py
```

El script compara `DetectionOnly` (detección sin bloqueo) y `On` (detección y bloqueo), con los siguientes resultados esperados:

| Prueba | DetectionOnly | On |
| --- | ---: | ---: |
| Solicitud legítima | 200 | 200 |
| Solicitud sin JWT | 401 | 401 |
| XSS | 200 | 403 |
| Inyección SQL | 200 | 403 |
| Path Traversal | 200 | 403 |
| Método PUT no permitido | 405 | 403 |
| XSS en el login | 401 | 403 |

También mide latencia, CPU y memoria con 30 solicitudes legítimas por modo. Cada ejecución crea una carpeta nueva en `docs/fase4/evidencia/`, donde guarda `informe.md`, `resultados.json` y archivos CSV y JSON de evidencia.

Al finalizar, comprueba que el modo de bloqueo vuelva a estar activo:

```sh
docker compose exec waf printenv MODSEC_RULE_ENGINE
```

Debe mostrar `On`.

**Prueba desde el frontend (bloqueo XSS y autorización OPA)**

Abre [localhost:3000](http://localhost:3000) y monitorea los logs desde otra terminal:

```sh
docker compose logs -f --tail=0 waf api-gateway identity-api billing-api
```

- En el login, escribe `<script>alert(1)</script>` como usuario y una contraseña ficticia. En Network verifica que el POST a `/auth/login` devuelva **403**. En los logs del WAF, identifica las reglas XSS y la regla de bloqueo `949110`.
- Inicia sesión con `cliente_demo` y consulta su factura de prueba: debe devolver **200**. Intenta anularla: debe devolver **403**, con `opa_decision: DENY` en Billing API.

El primer 403 corresponde a inspección de contenido por el WAF; el segundo, a autorización de negocio mediante OPA. Ejecuta estas pruebas únicamente en el entorno local y evita compartir logs que contengan tokens o contraseñas.

### 8. Apagar y conservar los datos

```sh
docker compose down
```

Para volver a iniciar, repite el paso 3.

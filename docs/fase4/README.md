# Fase 4 · Consultoría Top — WAF de aplicaciones web

Proyecto Secunitec Corp. · Arquitectura de Sistemas Informáticos · UNITEC

**Rama:** `feature/fase4-waf`

**Tecnología incorporada:** ModSecurity + OWASP Core Rule Set 4.25.2 (Apache LTS).

## 1. Alcance y justificación ejecutiva

La plataforma expone endpoints de autenticación, facturación y auditoría. Una solicitud HTTP manipulada puede intentar inyectar expresiones SQL o contenido ejecutable en un contexto HTML. El WAF agrega una barrera de inspección en el perímetro antes del API Gateway, para reducir la superficie expuesta y registrar eventos de seguridad. No demuestra por sí mismo una vulnerabilidad SQLi/XSS en el backend ni sustituye consultas parametrizadas, validación, JWT, OPA, límites de peticiones o codificación de salida.

La propuesta fortalece la defensa en profundidad y permite producir evidencia de prevención y monitoreo. En una solución financiera, esto favorece la continuidad operativa, la investigación de intentos de abuso y la trazabilidad requerida por controles de seguridad de aplicaciones. No equivale a una certificación de cumplimiento.

La fase 4 exige una implementación funcional en Docker Compose, evidencia empírica antes/después, medición del impacto en latencia/recursos y una justificación ejecutiva (enunciado, §2.4, p. 9; rúbrica, p. 12). Esta rama incorpora la implementación y el mecanismo de medición. Los resultados empíricos se generan al ejecutar las pruebas; no se presentan valores simulados como mediciones.

## 2. Arquitectura y fronteras

```mermaid
flowchart LR
  C["Navegador / cliente local"]
  subgraph edge["TB1 — edge_net"]
    F["Front-end :3000"]
    W["WAF :8080\nModSecurity + CRS"]
    G["API Gateway YARP\nJWT + Rate Limiting"]
  end
  subgraph app["TB2 — app_net (interna)"]
    I["Identity API"]
    B["Billing API"]
    O["OPA (RBAC/ABAC)"]
  end
  subgraph data["TB3 — data_net (interna)"]
    S["PostgreSQL"]
    M["MongoDB"]
  end
  C --> F
  C -->|HTTP a localhost:8080| W
  W -->|solicitud permitida| G
  W -->|ataque bloqueado: 403| C
  G --> I
  G --> B
  B --> O
  I --> S
  B --> S
  B --> M
```

El navegador obtiene el panel en el puerto 3000 y consume la API en el 8080, sin cambios en las URLs originales. El host publica el puerto del WAF, no el del Gateway; el WAF reenvía a `http://api-gateway:8080` por `edge_net`. Los servicios internos, OPA y las bases de datos no publican puertos. En la composición original, el Gateway era el ingreso directo de las solicitudes a la API. El WAF se incorpora como extensión del ingreso en TB1; no cambia las políticas internas de TB2/TB3.

La ausencia de un puerto publicado del Gateway reduce el bypass desde el host a través de puertos publicados; no evita el acceso por un contenedor ya comprometido dentro de una red compartida. Las redes internas se conservan como en el proyecto original.

## 3. Configuración implementada

| Control | Valor |
|---|---|
| Imagen | `owasp/modsecurity-crs:4.25.2-apache-lts` |
| Proxy destino | `http://api-gateway:8080` |
| Puerto del host | `127.0.0.1:${GATEWAY_PORT}` (8080 por defecto) |
| Motor | `On` por defecto; `DetectionOnly` para el comparativo |
| Paranoia (bloqueo/detección) | 1 / 1 |
| Umbrales de anomalías | entrada 5; salida 4 |
| Métodos admitidos | GET, HEAD, POST, DELETE, OPTIONS |
| Auditoría | `RelevantOnly`, JSON, partes AHZ (sin registrar bloques completos de cabeceras/cuerpos) |
| Hardening de Apache | `SERVER_TOKENS=Prod`, `SERVER_SIGNATURE=Off`, `X_FRAME_OPTIONS=DENY` |

CRS clasifica patrones, asigna puntuaciones de anomalía y permite que ModSecurity tome una acción disruptiva cuando el umbral se supera. `DetectionOnly` inspecciona y registra, pero no bloquea; `On` añade la aplicación efectiva de la política.

Los métodos permitidos conservan DELETE para la anulación de facturas y OPTIONS para el preflight CORS. La imagen dispone de healthcheck propio; Compose espera que el WAF esté saludable antes de iniciar el front-end (y el WAF espera al Gateway).

## 4. Despliegue reproducible

En Git Bash/WSL/Linux, desde la raíz de la rama:

```sh
git branch --show-current
# feature/fase4-waf
# Solo si todavía no existe .env:
sh init-env.sh
docker compose up --build -d
docker compose ps
docker compose exec waf printenv MODSEC_RULE_ENGINE
```

El último comando debe mostrar `On`. Si reutilizas tu propio `.env` y contiene `WAF_RULE_ENGINE=DetectionOnly`, cambia esa línea a `WAF_RULE_ENGINE=On` y recrea solo dicho servicio:

```sh
docker compose up -d --no-deps --force-recreate waf
```

No sobrescribas un .env existente si conservas volúmenes de bases de datos: las credenciales deben corresponder a las usadas al inicializarlas. Evita `docker compose down -v` si tienes datos que conservar. En una instalación original con datos previos, consulta el paso de migración de la cola de auditoría en el README principal.

## 5. Evidencia manual antes y después

Abre una terminal para los logs y otra para las solicitudes. Usa **exclusivamente el laboratorio local**, sin JWT ni credenciales reales en estas pruebas.

```sh
docker compose logs -f --tail=0 waf
```

Primero, activa temporalmente la detección (sin cambiar el archivo .env):

```sh
WAF_RULE_ENGINE=DetectionOnly docker compose up -d --no-deps --force-recreate waf
```

Espera que el WAF esté saludable con `docker compose ps` y vuelve a abrir el seguimiento de logs si se interrumpe. Ejecuta:

```sh
curl -i http://localhost:8080/
curl -i http://localhost:8080/api/facturas/1
curl -i -G "http://localhost:8080/" --data-urlencode 'q=<script>alert(1)</script>'
curl -i -G "http://localhost:8080/" --data-urlencode 'id=1 UNION SELECT NULL'
curl -i -G "http://localhost:8080/" --data-urlencode 'file=../../../../etc/passwd'
curl -i -X PUT http://localhost:8080/
```

Espera una ventana completa del rate limiter y cambia a bloqueo:

```sh
WAF_RULE_ENGINE=On docker compose up -d --no-deps --force-recreate waf
docker compose exec waf printenv MODSEC_RULE_ENGINE
```

Repite exactamente las mismas solicitudes y captura las respuestas HTTP y los logs. Para identificar la procedencia del 403, busca reglas CRS 941xxx (XSS), 942xxx (SQLi), 949110 (evaluación de puntuación) y el mensaje de denegación. No confundas el 403 de ModSecurity con el 403 de OPA: estas pruebas de inyección emplean una ruta pública sin JWT. Si tienes un 403 inesperado, revisa el log; el código por sí solo no identifica la regla.

| Prueba | DetectionOnly (esperado) | On (esperado) |
|---|---:|---:|
| GET / legítimo | 200 | 200 |
| GET /api/facturas/1 sin JWT | 401 | 401 |
| GET / con XSS | 200 + registro | 403 + registro |
| GET / con SQLi | 200 + registro | 403 + registro |
| GET / con Path Traversal | 200 + registro | 403 + registro |
| PUT / fuera de la lista permitida | 405 del Gateway | 403 del WAF |

La tabla contiene **resultados esperados**, no resultados observados por el autor de este documento. Los resultados deben contrastarse con las pruebas reales y su captura. Un falso positivo o un payload no detectado se documenta como hallazgo; no se fuerza el código de respuesta.

Comprueba que no haya exposición directa del Gateway:

```sh
docker compose ps
docker compose port waf 8080
docker compose port api-gateway 8080
docker network inspect secunitec_edge_net
docker network inspect secunitec_app_net
docker network inspect secunitec_data_net
```

El comando de puerto del Gateway debe indicar que no hay publicación. Verifica también el panel en `http://localhost:3000` con tus usuarios de prueba: login, emisión/consulta/anulación y auditoría según permisos, y el rechazo JWT 401. Ninguna de las pruebas automatizadas de inyección modifica facturas.

## 6. Medición automatizada del antes/después (obligatoria para la rúbrica)

Requisitos: Docker Desktop iniciado, Docker Compose v2, Python 3.9+ y todos los contenedores saludables. No ejecutes JMeter, k6 ni el panel en paralelo con esta medición.

Deja `WAF_RULE_ENGINE=On` como valor persistente de .env (o no definas la variable; el Compose usa On por defecto). Desde la raíz:

```sh
python3 tests/waf/compare.py
```

En Windows usa `py -3 tests/waf/compare.py` si tu ejecutable se llama `py`.

El script recrea solo el WAF para `DetectionOnly` y `On`, verifica el modo del motor, ejecuta los seis casos anteriores, y en cada configuración mide 30 solicitudes legítimas secuenciales con el mismo ritmo ajustado por la configuración de Rate Limiting. Incluye calentamiento, una ventana de enfriamiento y mediciones de CPU/RAM de Gateway y WAF mediante `docker stats` durante la carga. El modo On se restaura al terminar (también ante errores manejables); si Docker falla o se fuerza la terminación, verifícalo manualmente con los comandos del §4.

Puedes ampliar la muestra:

```sh
python3 tests/waf/compare.py --samples 60
```

Los archivos se generan dentro de `docs/fase4/evidencia/<fecha-hora>/`:

- `informe.md`: tablas comparativas de HTTP, latencia media y p95, CPU media/pico y RAM media, evidencia CRS, y cabeceras.
- `resultados.json`: resultados reales y veredictos de cada modo.
- `DetectionOnly-pruebas.csv` y `On-pruebas.csv`: prueba por prueba y latencia.
- `*-latencia.csv`: muestras crudas del benchmark legítimo.
- `*-recursos.csv`: telemetría por contenedor.
- `*-reglas.json`: resumen acotado de IDs CRS y señales de denegación extraído de logs reales.

El script retorna código distinto de cero si una aserción, los registros de detección o la medición de recursos no se verifican. Si hay HTTP 429 durante las muestras legítimas, no uses la comparación de latencia como válida; deja al sistema en reposo y repite. Esta no es una prueba de estrés de Fase 3: mide la diferencia en una carga baja controlada.

**Interpretación:** la diferencia de latencia entre DetectionOnly y On mide el cambio de modo del mismo WAF, no todo el coste de introducir un proxy. Para comparar la arquitectura original sin WAF frente a la nueva arquitectura, sigue el procedimiento opcional de la sección siguiente.

### 6.1. Línea base adicional: rama main sin WAF

Si se requiere cuantificar el coste completo de añadir el WAF, utiliza el mismo benchmark contra main, antes de medir la rama nueva. En una terminal Git Bash/WSL y partiendo de la rama de Fase 4:

```sh
# detener el entorno de Fase 4 sin eliminar volúmenes
docker compose down
git worktree add ../secunitec-baseline main
# copia local y privada (mismas credenciales y parámetros)
cp .env ../secunitec-baseline/.env
(cd ../secunitec-baseline && docker compose up --build -d)
(cd ../secunitec-baseline && docker compose ps)
# Espera a que los servicios sean saludables antes de continuar
python3 tests/waf/compare.py --baseline --project-dir ../secunitec-baseline
(cd ../secunitec-baseline && docker compose down)
# vuelve a iniciar la fase 4; no cambies la muestra ni el equipo
docker compose up --build -d
docker compose ps
python3 tests/waf/compare.py
```

Los dos directorios de resultados contienen el mismo tipo de métricas. Compara `baseline` con `On` para el efecto integral de añadir el WAF, y `DetectionOnly` con `On` para mostrar la activación del bloqueo. La arquitectura original no tiene un contenedor WAF: su CPU/RAM se registra como no aplicable, no como una medición. Conserva las evidencias de ambas ejecuciones y elimina la copia de .env de la línea base cuando termine el trabajo.

## 7. Plantilla para el informe técnico y la exposición

Completa con los resultados de `informe.md` generado, las capturas de consola y los logs anonimizados.

| Indicador | Antes: main (opcional) | Antes: DetectionOnly | Después: On |
|---|---|---|---|
| SQLi — HTTP y regla CRS | Pendiente | Pendiente | Pendiente |
| XSS — HTTP y regla CRS | Pendiente | Pendiente | Pendiente |
| Latencia media (ms) | Pendiente | Pendiente | Pendiente |
| p95 (ms) | Pendiente | Pendiente | Pendiente |
| CPU media Gateway (%) | Pendiente | Pendiente | Pendiente |
| RAM media Gateway (MiB) | Pendiente | Pendiente | Pendiente |
| CPU media y pico WAF (%) | No aplica | Pendiente | Pendiente |
| RAM media WAF (MiB) | No aplica | Pendiente | Pendiente |

Para el informe: explica la mejora de seguridad a partir de los códigos de HTTP y los IDs de regla, cuantifica la diferencia en latencia y recursos, identifica posibles falsos positivos y justifica si el coste operativo observado es aceptable para el negocio. Añade capturas de Docker Compose, el modo activo, una solicitud válida, SQLi/XSS antes y después y el log del bloqueo. No declares una mejora de disponibilidad o ahorro de recursos sin medición.

## 8. Limitaciones y seguridad operativa

- El WAF es una capa adicional, no reemplaza autorizaciones ni controles de aplicación.
- Se mantiene el protocolo HTTP local del laboratorio y el puerto ligado a loopback. En producción se requiere TLS y un diseño de ingreso apropiado.
- Se conserva la variante Apache LTS que se usó en las pruebas iniciales. Apache puede agregar `Server: Apache` aunque Kestrel suprima su propia cabecera. El script registra su presencia y las cabeceras defensivas; no atribuye falsamente la supresión total al WAF. Revisa `curl -I http://localhost:8080/` y el requisito de anti-fingerprinting de Fase 2 antes de la defensa. El test original `tests/functional.py` exige que la cabecera Server no contenga un valor; puede fallar por este motivo sin implicar una falla de detección SQLi/XSS.
- La partición del rate limiter original usa la IP remota del socket del Gateway. Tras un proxy, puede corresponder al WAF, no al cliente individual. El laboratorio es local; en una implementación multi-cliente se deben diseñar encabezados reenviados y proxies confiables, evitando confiar en cabeceras arbitrarias del cliente.
- La auditoría reduce el registro de cuerpos y cabeceras completas, pero los mensajes de reglas pueden incluir datos coincidentes. No publiques logs sin anonimizar ni tokens/contraseñas. Los resultados locales se excluyen de Git para su revisión antes de integrarlos al informe.
- `DetectionOnly` no es un modo protector. Al finalizar, confirma `On` y un 403 por la petición de prueba.

## 9. Referencias técnicas

- OWASP Core Rule Set. (s. f.). *ModSecurity CRS Docker images*. https://github.com/coreruleset/modsecurity-crs-docker
- OWASP Core Rule Set. (s. f.). *OWASP Core Rule Set documentation*. https://coreruleset.org/docs/
- ModSecurity. (s. f.). *Configuration directives*. https://modsecurity.org/docs/3-reference-manual/3-2-configuration-directives/
- UNITEC. (2026). *Proyecto final de equipo: Arquitectura y ciberseguridad: Auditoría, diseño y resiliencia para Secunitec Corp.* [Enunciado de evaluación], §2.4, p. 9 y rúbrica de p. 12.

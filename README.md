# Secunitec · Facturación y auditoría

Proyecto de Arquitectura de Sistemas Informáticos (CS74101) · UNITEC

### 1. Descargar

Usa una terminal de macOS, Linux o WSL con Git, OpenSSL y Docker Compose. Inicia Docker.

```sh
git clone https://github.com/alexismejiaf/Systems-Architecture-Final-Project.git
cd Systems-Architecture-Final-Project
```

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

Espera a que los siete servicios indiquen `healthy`.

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

Si aparece **429**, espera 10 segundos. El gateway escucha en [localhost:8080](http://localhost:8080).

### 6. Pruebas de carga y seguridad (JMeter y k6)

Ejecuta las pruebas **desde la raíz del repo**, con los siete servicios en `healthy`. Corre una a la vez: el límite del gateway es por IP, así que k6 y JMeter no deben coincidir. Espera 10 segundos entre una prueba y otra.

Requisitos: [Apache JMeter](https://jmeter.apache.org/) 5.6 o superior y [Grafana k6](https://grafana.com/docs/k6/latest/set-up/install-k6/) en el `PATH`. Python 3 solo es necesario para el resumen opcional de JMeter.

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

### 7. Apagar y conservar los datos

```sh
docker compose down
```

Para volver a iniciar, repite el paso 3.

### Verificación de conflictos en las PR

GitHub Actions comprueba cada PR hacia `main` al abrirla, reabrirla, editarla o actualizar sus commits. Cada push a `main` vuelve a comprobar las PR abiertas. También puedes ejecutar **Actions → Conflictos de merge → Run workflow** desde `main`.

El estado `ci/merge-conflicts` falla si Git no puede fusionar las ramas o si el resultado introduce marcadores de conflicto. Abre los detalles del estado para ver los archivos afectados. La simulación no modifica las ramas ni ejecuta código de la PR.

Para reproducir la comprobación desde la rama propuesta, usa Bash y Git 2.38 o superior.

```sh
git fetch origin main
bash .github/scripts/check-merge.sh origin/main HEAD
```

Para impedir la fusión cuando falle la comprobación, configura `ci/merge-conflicts` como estado obligatorio en la regla de protección de `main` después de su primera ejecución.

### Verificación local antes de subir cambios

Desde la raíz del repositorio, ejecuta en Bash o Git Bash el siguiente comando al instalar o actualizar la verificación.

```sh
bash .github/scripts/install-pre-push.sh
```

El hook local comprueba cada rama que se envía a `origin` contra la última versión de `origin/main`. Cancela el push si detecta conflictos, marcadores nuevos o si no puede verificar la rama. Ignora etiquetas y eliminaciones. Funciona aunque cambies de rama porque guarda una copia del verificador en el directorio de Git. Respeta los hooks personalizados existentes.

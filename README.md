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

### 6. Fase 4: WAF (ModSecurity + OWASP CRS)

Esta rama añade un WAF con bloqueo por defecto, sin cambiar las URLs del panel ni de la API. El Gateway ya no publica un puerto directo al host. Consulta [Fase 4: diseño, pruebas y métricas](docs/fase4/README.md) para reproducir las pruebas SQLi/XSS y el comparativo Antes vs. Después.

Con los contenedores saludables, ejecuta desde la raíz:

```sh
python3 tests/waf/compare.py
```

Genera resultados locales en `docs/fase4/evidencia/` y restaura el modo `On`. No compartas el archivo `.env` ni los logs sin revisar.

### 7. Apagar y conservar los datos

```sh
docker compose down
```

Para volver a iniciar, repite el paso 3.

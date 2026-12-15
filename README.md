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

### 6. Apagar y conservar los datos

```sh
docker compose down
```

Para volver a iniciar, repite el paso 3.

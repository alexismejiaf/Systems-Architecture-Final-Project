// =============================================================================
// GRAFANA k6 · SPIKE & RATE LIMITING CAPA 7 · POST /auth/login
// Proyecto Final: Arquitectura y Ciberseguridad — Secunitec Corp. (Q4-2026)
// =============================================================================
// OBJETIVO (Tabla 6, Fase 3):
//   Demostrar que el API Gateway se defiende con HTTP 429 al superar la cuota,
//   sin colapsar (HTTP 5xx = 0 %) y se recupera limpiamente en el enfriamiento.
//
// POR QUÉ LAS PAUSAS CAMBIAN POR ETAPA:
//   El Gateway limita /auth/login a 6 peticiones por ventana de 10 s por IP
//   (Math.Min(6, RATE_LIMIT_PERMIT_LIMIT)). Con 10-20 VUs sin pausas, hasta la
//   línea base recibiría 429. Por eso:
//     - Línea base : 10 VUs con pausas largas (~0.3 req/s en total, bajo la cuota)
//     - Spike      : hasta 200 VUs con pausas mínimas (cuota superada de inmediato)
//     - Recovery   : solo los primeros 10 VUs generan tráfico (el ataque terminó)
//
// EJECUCIÓN (desde la raíz del repo, con la plataforma healthy):
//   export TEST_PASS=$(grep '^TEST_PASS=' .env | cut -d= -f2-)
//   k6 run tests/k6/stress_rate_limit.js
//
// RESUMEN JSON: se escribe en SUMMARY_FILE (tests/k6/results/k6_summary.json, relativo a la
// raíz del repo); la carpeta debe existir (mkdir -p tests/k6/results). k6 no la crea.
// k6 termina con código 99 si algún threshold falla.
//
// IMPORTANTE: el límite es por IP. No lo ejecutes al mismo tiempo que JMeter y
// espera ~10 s desde cualquier corrida anterior.
// =============================================================================

import http from 'k6/http';
import { check, sleep } from 'k6';
import { Counter, Rate } from 'k6/metrics';

// ---------- Parámetros ----------
const num = (k, d) => {
  const v = __ENV[k];
  return v !== undefined && v !== '' && Number.isFinite(Number(v)) ? Number(v) : d;
};
const GATEWAY_URL   = __ENV.GATEWAY_URL || 'http://localhost:8080';
const TEST_USER     = __ENV.TEST_USER || 'facturador_demo';
const TEST_PASS     = __ENV.TEST_PASS || '';
const WINDOW_S      = num('RATE_LIMIT_WINDOW_SECONDS', 10);
const BASE_VUS      = num('BASE_VUS', 10);      // Etapa 1 y 3 (rango del enunciado: 10-20)
const SPIKE_VUS     = num('SPIKE_VUS', 200);    // Etapa 2 (rango del enunciado: 100-250+)
const BASE_S        = num('BASE_SECONDS', 60);
const SPIKE_S       = num('SPIKE_SECONDS', 40);
const RECOVERY_S    = num('RECOVERY_SECONDS', 60);
const DRAIN_S       = num('DRAIN_SECONDS', WINDOW_S + 2); // al inicio del enfriamiento, deja expirar la ventana
const LAT_P50       = num('LAT_P50_MS', 500);
const LAT_P95       = num('LAT_P95_MS', 1000);
const LAT_P99       = num('LAT_P99_MS', 2000);
const SUMMARY_FILE  = __ENV.SUMMARY_FILE || 'tests/k6/results/k6_summary.json';

// Pausas (segundos) por fase. Bajo la cuota: ≤ ~3 logins por ventana en promedio.
const BASE_THINK    = () => 25 + Math.random() * 15;   // 25-40 s
const SPIKE_THINK   = () => 0.1;
const RECOVER_THINK = () => 25 + Math.random() * 30;   // 25-55 s

const PHASES = ['baseline', 'spike', 'recovery_drain', 'recovery'];
function phaseAt(t) {
  if (t < BASE_S) return 'baseline';
  if (t < BASE_S + SPIKE_S) return 'spike';
  if (t < BASE_S + SPIKE_S + DRAIN_S) return 'recovery_drain';
  return 'recovery';
}

// ---------- Métricas personalizadas (Método USE: Errors / defensa L7) ----------
const c2xx        = new Counter('secunitec_http_2xx_total');
const c429        = new Counter('secunitec_http_429_total');
const c5xx        = new Counter('secunitec_http_5xx_total');
const cUnexpected = new Counter('secunitec_http_unexpected_total'); // ni 200 ni 429 (401, 5xx, timeouts, status 0)
const r5xx        = new Rate('secunitec_http_5xx_rate');
const r429        = new Rate('secunitec_http_429_rate');
const r200        = new Rate('secunitec_http_200_rate');

// 200 y 429 son respuestas esperadas; así http_req_failed solo marca lo inesperado.
http.setResponseCallback(http.expectedStatuses(200, 429));

// ---------- Opciones: 3 etapas + thresholds explícitos ----------
const servedLatency = [`p(50)<${LAT_P50}`, `p(95)<${LAT_P95}`, `p(99)<${LAT_P99}`];
const thresholds = {
  // Meta estricta de resiliencia: CERO errores 5xx y cero respuestas inesperadas
  secunitec_http_5xx_rate: ['rate==0'],
  secunitec_http_5xx_total: ['count==0'],
  secunitec_http_unexpected_total: ['count==0'],
  // Pico: el limitador debe activarse (proporción alta de 429) sin bloquear toda la cuota legítima
  'secunitec_http_429_rate{phase:spike}': ['rate>0.5'],
  'secunitec_http_2xx_total{phase:spike}': ['count>0'],
  // Línea base y recuperación: tráfico legítimo debe recibir 200 (tolera 1 de cada 10)
  'secunitec_http_200_rate{phase:baseline}': ['rate>=0.9'],
  'secunitec_http_200_rate{phase:recovery}': ['rate>=0.9'],
  // Latencia p50 / p95 / p99 (global y por fase)
  http_req_duration: [`p(50)<${LAT_P50}`, `p(95)<${LAT_P95 * 1.5}`, `p(99)<${LAT_P99 * 1.5}`],
  'http_req_duration{phase:baseline}': servedLatency,
  'http_req_duration{phase:spike}': [`p(50)<${LAT_P50}`, `p(95)<${LAT_P95 * 1.5}`, `p(99)<${LAT_P99 * 1.5}`],
  'http_req_duration{phase:recovery}': servedLatency,
  // Controles funcionales (control de respuesta, sin colapso y sin cabecera Server)
  checks: ['rate>0.99'],
};
// Umbrales triviales que solo fuerzan a k6 a calcular las sub-métricas por fase (tabla del resumen).
for (const p of PHASES) {
  for (const m of ['2xx', '429', '5xx', 'unexpected']) thresholds[`secunitec_http_${m}_total{phase:${p}}`] ||= ['count>=0'];
}
thresholds['http_req_duration{phase:recovery_drain}'] = ['p(50)>=0'];

export const options = {
  scenarios: {
    login_spike: {
      executor: 'ramping-vus',
      startVUs: BASE_VUS,
      gracefulRampDown: '5s',
      gracefulStop: '5s',
      stages: [
        { duration: `${BASE_S}s`,     target: BASE_VUS },   // Etapa 1: línea base estable (HTTP 200)
        { duration: `${SPIKE_S}s`,    target: SPIKE_VUS },  // Etapa 2: rampa agresiva (HTTP 429 defensivo)
        { duration: `${RECOVERY_S}s`, target: BASE_VUS },   // Etapa 3: enfriamiento / recovery (vuelta a HTTP 200)
      ],
    },
  },
  thresholds,
  summaryTrendStats: ['avg', 'min', 'med', 'p(90)', 'p(95)', 'p(99)', 'max'],
};

// ---------- setup: valida credenciales y deja expirar la ventana del limitador ----------
export function setup() {
  if (!TEST_PASS) {
    throw new Error('Falta TEST_PASS. Ejecuta: export TEST_PASS=$(grep "^TEST_PASS=" .env | cut -d= -f2-)');
  }
  const res = http.post(`${GATEWAY_URL}/auth/login`, JSON.stringify({ username: TEST_USER, password: TEST_PASS }),
    { headers: { 'Content-Type': 'application/json' }, tags: { phase: 'setup' } });
  if (res.status !== 200) {
    throw new Error(`Login previo devolvió HTTP ${res.status} (${res.error || 'sin error de red'}). ` +
      'Verifica GATEWAY_URL, TEST_USER/TEST_PASS y que los servicios estén healthy.');
  }
  sleep(WINDOW_S + 1); // la petición de arriba no debe contar contra la línea base
  return { start: Date.now() };
}

// ---------- Iteración de cada VU ----------
const params = (phase) => ({ headers: { 'Content-Type': 'application/json' }, tags: { phase }, timeout: '10s' });
const payload = JSON.stringify({ username: TEST_USER, password: TEST_PASS });

export default function (data) {
  let phase = phaseAt((Date.now() - data.start) / 1000);

  // Tras el spike solo los primeros BASE_VUS VUs generan tráfico; el resto espera a que k6 los retire.
  if ((phase === 'recovery_drain' || phase === 'recovery') && __VU > BASE_VUS) { sleep(1); return; }

  // Escalona el primer login de la línea base para no concentrar 10 peticiones en el segundo 0.
  if (__ITER === 0 && phase === 'baseline') {
    sleep(Math.random() * 40);
    phase = phaseAt((Date.now() - data.start) / 1000);
  }

  const res = http.post(`${GATEWAY_URL}/auth/login`, payload, params(phase));

  const is200 = res.status === 200;
  const is429 = res.status === 429;
  const is5xx = res.status >= 500;
  const tag = { phase };
  if (is200) c2xx.add(1, tag);
  if (is429) c429.add(1, tag);
  if (is5xx) c5xx.add(1, tag);
  if (!is200 && !is429) cUnexpected.add(1, tag);
  r5xx.add(is5xx, tag);
  r429.add(is429, tag);
  r200.add(is200, tag);

  check(res, {
    'respuesta controlada (200 o 429 defensivo)': (r) => r.status === 200 || r.status === 429,
    'sin colapso de servidor (no 5xx)': (r) => r.status < 500,
    'sin cabecera Server ni X-Powered-By': (r) => !r.headers['Server'] && !r.headers['X-Powered-By'],
    'login 200 entrega access_token': (r) => r.status !== 200 || !!r.json('access_token'),
  }, tag);

  sleep(phase === 'spike' ? SPIKE_THINK() : phase === 'baseline' ? BASE_THINK() : RECOVER_THINK());
}

// ---------- Resumen: consola + JSON de evidencia ----------
const pad = (s, n) => String(s).padEnd(n);
const num0 = (data, name, key) => {
  const m = data.metrics[name];
  return m && m.values && m.values[key] !== undefined ? m.values[key] : 0;
};
const ms = (v) => `${Math.round(v)} ms`;

export function handleSummary(data) {
  const L = [];
  L.push('', '=== RESUMEN k6 · POST /auth/login · Secunitec ===');
  L.push(`Perfil: ${BASE_VUS} VUs (${BASE_S}s) -> ${SPIKE_VUS} VUs (${SPIKE_S}s) -> ${BASE_VUS} VUs (${RECOVERY_S}s)`, '');
  L.push(pad('Fase', 16) + pad('Peticiones', 12) + pad('200', 8) + pad('429', 9) + pad('5xx', 6) + pad('Otras', 7) + pad('p50', 10) + pad('p95', 10) + 'p99');
  for (const p of PHASES) {
    const g = (m) => num0(data, `secunitec_http_${m}_total{phase:${p}}`, 'count');
    const d = (k) => num0(data, `http_req_duration{phase:${p}}`, k);
    L.push(pad(p, 16) + pad(g('2xx') + g('429') + g('unexpected'), 12) + pad(g('2xx'), 8) + pad(g('429'), 9) + pad(g('5xx'), 6) +
      pad(g('unexpected'), 7) + pad(ms(d('med')), 10) + pad(ms(d('p(95)')), 10) + ms(d('p(99)')));
  }
  const t5 = num0(data, 'secunitec_http_5xx_total', 'count');
  const spike429 = num0(data, 'secunitec_http_429_rate{phase:spike}', 'rate');
  const rec200 = num0(data, 'secunitec_http_200_rate{phase:recovery}', 'rate');
  L.push('', `HTTP 5xx total      : ${t5} (meta = 0)`);
  L.push(`HTTP 429 en el pico : ${(spike429 * 100).toFixed(1)} % de las peticiones del spike`);
  L.push(`Recuperación        : ${(rec200 * 100).toFixed(1)} % de HTTP 200 tras el enfriamiento (meta >= 90 %)`);
  L.push(`Latencia global     : p50 ${ms(num0(data, 'http_req_duration', 'med'))} · p95 ${ms(num0(data, 'http_req_duration', 'p(95)'))} · p99 ${ms(num0(data, 'http_req_duration', 'p(99)'))}`);
  L.push(`Iteraciones/s       : ${num0(data, 'iterations', 'rate').toFixed(1)} · Duración de prueba: ${Math.round((data.state && data.state.testRunDurationMs || 0) / 1000)} s`, '');

  L.push('Thresholds:');
  let failed = 0;
  for (const [name, m] of Object.entries(data.metrics)) {
    for (const [expr, t] of Object.entries(m.thresholds || {})) {
      if (expr.endsWith('>=0')) continue; // umbrales auxiliares de la tabla
      const ok = typeof t === 'object' ? t.ok : !t;
      if (!ok) failed++;
      L.push(`  ${ok ? 'OK   ' : 'FALLA'} ${name}  ${expr}`);
    }
  }
  L.push('', failed === 0 ? 'RESULTADO: todos los thresholds cumplidos.' : `RESULTADO: ${failed} threshold(s) incumplidos.`, '');

  return { stdout: L.join('\n'), [SUMMARY_FILE]: JSON.stringify(data, null, 2) };
}

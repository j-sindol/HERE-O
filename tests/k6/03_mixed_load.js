/**
 * 시나리오 3: 혼합 부하 (실제 화재 상황 시뮬레이션)
 * REST API + WebSocket 동시 실행
 *
 * 구성:
 *   70% → REST API 사용자 (빌딩/인시던트 조회)
 *   30% → WebSocket 구독자 (실시간 모니터링)
 *
 * 실행:
 *   k6 run 03_mixed_load.js
 */
import http from 'k6/http';
import ws from 'k6/ws';
import { check, sleep } from 'k6';
import { Trend, Rate } from 'k6/metrics';
import { API_BASE, WS_URL, BUILDING_ID, THRESHOLDS } from './config.js';

const restLatency  = new Trend('mixed_rest_latency_ms', true);
const wsConnectMs  = new Trend('mixed_ws_connect_ms', true);
const errorRate    = new Rate('mixed_error_rate');

export const options = {
  scenarios: {
    rest_users: {
      executor: 'ramping-vus',
      startVUs: 0,
      stages: [
        { duration: '1m', target: 70  },
        { duration: '4m', target: 140 },
        { duration: '2m', target: 0   },
      ],
      exec: 'restScenario',
    },
    ws_subscribers: {
      executor: 'ramping-vus',
      startVUs: 0,
      stages: [
        { duration: '1m', target: 30  },
        { duration: '4m', target: 60  },
        { duration: '2m', target: 0   },
      ],
      exec: 'wsScenario',
    },
  },
  thresholds: {
    'mixed_rest_latency_ms': ['p(95)<2000'],
    'mixed_ws_connect_ms':   ['p(95)<3000'],
    'mixed_error_rate':      ['rate<0.05'],
  },
};

export function restScenario() {
  const res = http.get(`${API_BASE}/buildings?page=0&size=20`);
  restLatency.add(res.timings.duration);
  errorRate.add(res.status !== 200);
  check(res, { 'rest 200': (r) => r.status === 200 });
  sleep(1);
}

function stompFrame(command, headers = {}, body = '') {
  const h = Object.entries(headers).map(([k, v]) => `${k}:${v}`).join('\n');
  return `${command}\n${h}\n\n${body}\x00`;
}

export function wsScenario() {
  const t0 = Date.now();

  ws.connect(`${WS_URL}/websocket`, {}, function (socket) {
    socket.on('open', () => {
      wsConnectMs.add(Date.now() - t0);
      socket.send(stompFrame('CONNECT', { 'accept-version': '1.2', 'heart-beat': '0,0' }));
    });

    socket.on('message', (data) => {
      if (data && data.includes('CONNECTED')) {
        socket.send(stompFrame('SUBSCRIBE', {
          id: 'sub-0',
          destination: `/topic/buildings/${BUILDING_ID}/live`,
        }));
      }
    });

    socket.on('error', () => errorRate.add(1));
    socket.setTimeout(() => { socket.close(); }, 20000);
  });

  sleep(1);
}

export function handleSummary(data) {
  return {
    '../results/before/03_mixed_load_summary.json': JSON.stringify(data, null, 2),
  };
}

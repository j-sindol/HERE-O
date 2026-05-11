/**
 * 시나리오 2: WebSocket STOMP 동시 연결 측정
 * 대상: wss://k14a206.p.ssafy.io/ws (STOMP over SockJS)
 *
 * 측정 항목:
 *   - 연결 성공률
 *   - STOMP CONNECTED 수신까지 지연
 *   - 브로드캐스트 메시지 수신 지연 (fire-buildings 토픽)
 *
 * 실행:
 *   k6 run 02_websocket_stomp.js
 */
import ws from 'k6/ws';
import { check, sleep } from 'k6';
import { Counter, Trend, Rate } from 'k6/metrics';
import { WS_URL } from './config.js';

const wsConnectTime    = new Trend('ws_connect_ms', true);
const wsMessageLatency = new Trend('ws_broadcast_latency_ms', true);
const wsConnected      = new Counter('ws_connected_total');
const wsError          = new Rate('ws_error_rate');

export const options = {
  stages: [
    { duration: '1m', target: 100 },
    { duration: '3m', target: 500 },
    { duration: '2m', target: 500 },
    { duration: '1m', target: 0   },
  ],
  thresholds: {
    'ws_connect_ms':           ['p(95)<3000'],
    'ws_broadcast_latency_ms': ['p(95)<1000'],
    'ws_error_rate':           ['rate<0.05'],
  },
};

// STOMP 프레임 생성 헬퍼
function stompFrame(command, headers = {}, body = '') {
  const headerStr = Object.entries(headers)
    .map(([k, v]) => `${k}:${v}`)
    .join('\n');
  return `${command}\n${headerStr}\n\n${body}\x00`;
}

export default function () {
  const startTime = Date.now();
  let connected = false;
  let firstBroadcastAt = null;

  const url = `${WS_URL}/websocket`;  // SockJS raw WebSocket endpoint

  const res = ws.connect(url, {}, function (socket) {
    socket.on('open', () => {
      wsConnectTime.add(Date.now() - startTime);

      // STOMP CONNECT 전송
      socket.send(stompFrame('CONNECT', {
        'accept-version': '1.2',
        'heart-beat': '0,0',
      }));
    });

    socket.on('message', (data) => {
      if (!data || data.trim() === '') return;  // heartbeat

      if (data.includes('CONNECTED') && !connected) {
        connected = true;
        wsConnected.add(1);

        // /topic/fire-buildings 구독
        socket.send(stompFrame('SUBSCRIBE', {
          id: 'sub-fire',
          destination: '/topic/fire-buildings',
        }));
      }

      if (data.includes('FIRE_BUILDINGS_SNAPSHOT') || data.includes('MESSAGE')) {
        if (!firstBroadcastAt) {
          firstBroadcastAt = Date.now();
          wsMessageLatency.add(firstBroadcastAt - startTime);
        }
      }
    });

    socket.on('error', () => {
      wsError.add(1);
    });

    // 30초 대기 후 정상 종료
    socket.setTimeout(() => {
      socket.send(stompFrame('DISCONNECT'));
      socket.close();
    }, 30000);
  });

  check(res, { 'ws status 101': (r) => r && r.status === 101 });
  wsError.add(!connected ? 1 : 0);

  sleep(1);
}

export function handleSummary(data) {
  return {
    '../results/before/02_websocket_stomp_summary.json': JSON.stringify(data, null, 2),
  };
}

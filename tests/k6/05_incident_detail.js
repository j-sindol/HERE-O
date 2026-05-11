/**
 * 시나리오 5: 인시던트 상세 조회 — C5 병목 증명
 *
 * 테스트 이유:
 *   IncidentService.getDetail()이 페이지네이션 없이 전체 스냅샷을 한 번에 로드한다.
 *   - 대상 incident: id=256 (FIRE, 90홈 × 1,080 ticks = 97,200개 스냅샷)
 *   - 화재 3시간 지속 시 실제로 쌓이는 데이터 규모
 *
 *   200 VU가 동시에 호출하면 97,200 × 200 = 약 1,944만 row 객체가 메모리에 올라와
 *   서버 OOM이 발생할 수 있어 낮은 VU(20명)로 독립 실행한다.
 *
 * 예상 결과 (Before):
 *   - 응답시간이 수초~수십초에 달할 것
 *   - 동시 요청이 늘수록 DB pool 고갈 또는 메모리 압박 발생
 *   - 이것이 페이지네이션 없는 설계의 실제 비용
 *
 * 실행:
 *   k6 run 05_incident_detail.js
 */
import http from 'k6/http';
import { check, sleep } from 'k6';
import { Trend, Rate } from 'k6/metrics';
import { API_BASE, INCIDENT_ID } from './config.js';

const incidentDetailLatency = new Trend('incident_detail_latency', true);
const errorRate = new Rate('error_rate');

export const options = {
  stages: [
    { duration: '30s', target: 5  },
    { duration: '1m',  target: 10 },
    { duration: '1m',  target: 20 },
    { duration: '1m',  target: 20 },
    { duration: '30s', target: 0  },
  ],
  thresholds: {
    // 의도적으로 높게 설정 — 얼마나 느린지 측정이 목적
    'incident_detail_latency': ['p(95)<60000'],
    'error_rate': ['rate<0.2'],
  },
};

export default function () {
  const headers = { 'Content-Type': 'application/json' };

  // 97,200개 스냅샷 전체 로드 — C5 병목 측정
  const res = http.get(`${API_BASE}/incidents/${INCIDENT_ID}`, {
    headers,
    timeout: '60s',
  });

  incidentDetailLatency.add(res.timings.duration);
  errorRate.add(res.status !== 200);
  check(res, { 'incident detail 200': (r) => r.status === 200 });

  sleep(2);
}

export function handleSummary(data) {
  return {
    '../results/before/05_incident_detail_summary.json': JSON.stringify(data, null, 2),
  };
}

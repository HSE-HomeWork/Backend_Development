import http from 'k6/http';
import { check } from 'k6';
import { SharedArray } from 'k6/data';
import { Rate } from 'k6/metrics';

const items = new SharedArray('items', () => JSON.parse(open('./items.json')));
const base = __ENV.BASE_URL || 'http://localhost:8000';
const rate = Number(__ENV.RATE || 100);
const available = new Rate('available');
const fast = new Rate('fast');

export const options = {
  scenarios: {
    predict: {
      executor: 'constant-arrival-rate',
      rate,
      timeUnit: '1s',
      duration: __ENV.DURATION || '1m',
      preAllocatedVUs: Math.max(20, Math.ceil(rate * 0.4)),
      maxVUs: Math.max(100, rate),
    },
  },
  thresholds: {
    available: ['rate>=0.995'],
    fast: ['rate>=0.99'],
    checks: ['rate>=0.995'],
    dropped_iterations: ['count==0'],
  },
  summaryTrendStats: ['med', 'p(95)', 'p(99)', 'max'],
};

export default function () {
  const id = items[Math.floor(Math.random() * items.length)];
  const response = http.get(`${base}/simple_predict?item_id=${id}`, {
    tags: { name: 'GET /simple_predict' },
  });
  available.add(response.status > 0 && response.status < 500);
  fast.add(response.status > 0 && response.timings.duration <= 400);
  check(response, { 'HTTP 200': (r) => r.status === 200 });
}

import http from 'k6/http';
import exec from 'k6/execution';
import { SharedArray } from 'k6/data';
import { Rate, Trend } from 'k6/metrics';

const url = (__ENV.BASE_URL || 'http://localhost:8000') + '/simple_predict';
const items = new SharedArray('items', () => JSON.parse(open('./items.json')));
const success = new Trend('success_ms', true);
const errors = new Rate('errors');
const recovery = new Trend('recovery_ms', true);
const seconds = 12;

export const options = {
  scenarios: {
    overload: {
      executor: 'constant-arrival-rate', rate: 1100, timeUnit: '1s',
      duration: seconds + 's', preAllocatedVUs: 360, gracefulStop: '5s',
    },
    probe: {
      executor: 'shared-iterations', exec: 'probe', startTime: seconds + 's',
      vus: 1, iterations: 1, maxDuration: '10s',
    },
  },
  summaryTrendStats: ['p(99)', 'max'],
};

function predict() {
  const id = items[Math.floor(Math.random() * items.length)];
  return http.get(`${url}?item_id=${id}`, { tags: { name: 'GET /simple_predict' } });
}

export default function () {
  const response = predict();
  errors.add(response.status !== 200);
  if (response.status === 200) success.add(response.timings.duration);
}

export function probe() {
  let streak = 0;
  while (streak < 3) {
    const response = predict();
    streak = response.status === 200 && response.timings.duration <= 400 ? streak + 1 : 0;
  }
  recovery.add(exec.instance.currentTestRunDuration - seconds * 1000);
}

// L1 page loads: students opening the app (Home, roadmap, bell, My Buddy), VUS of them at once.
// Each virtual user loads the pages, waits 1-3 s as a person would, and does it again. No model calls.
import { sleep } from "k6";
import { PAGE_LOADS, ensureLogin, loadPages } from "../lib/common.js";

// One level per run (VUS users at once for DURATION after a short ramp), so each level gets its own summary;
// `make l1` runs the levels 10, 50, 100 and 200 one after the other.
export const options = {
  noCookiesReset: true, // keep the login cookie across iterations (k6 clears it after each by default)
  scenarios: {
    pages: {
      executor: "ramping-vus",
      startVUs: 1,
      stages: [{ duration: "15s", target: Number(__ENV.VUS || 50) }, { duration: __ENV.DURATION || "45s", target: Number(__ENV.VUS || 50) }],
      gracefulRampDown: "30s",
    },
  },
  thresholds: {
    http_req_failed: ["rate<0.001"],
    "http_req_duration{name:GET /api/me/dashboard}": ["p(95)<1000"],
    // k6 only reports a per-endpoint breakdown for metrics that have a threshold: these always pass
    ...Object.fromEntries(PAGE_LOADS.filter((p) => p !== "/api/me/dashboard").map((p) => [`http_req_duration{name:GET ${p}}`, ["max>=0"]])),
  },
  summaryTrendStats: ["avg", "min", "med", "p(90)", "p(95)", "p(99)", "max"],
};

export default function () {
  ensureLogin();
  loadPages();
  sleep(1 + Math.random() * 2);
}

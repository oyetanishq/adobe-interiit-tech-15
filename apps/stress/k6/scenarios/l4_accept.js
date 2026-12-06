// L4 tool turn to accept: ask for a change of hours, get the preview card, accept it, reload the roadmap.
// Alternates 1 and 2 hours so every request is a real change. A preview that can't meet the goal comes back
// `impossible` (counted, not accepted); every accept of a pending one must be `accepted` or a clear `stale`.
import http from "k6/http";
import { check, sleep } from "k6";
import { Counter, Trend } from "k6/metrics";
import { BASE, JSON_H, chatTurn, ensureLogin, setFake } from "../lib/common.js";

const flowMs = new Trend("change_flow_ms", true);
const outcome = new Counter("accept_outcome");
let errorsShown = 0;

export const options = {
  noCookiesReset: true, // keep the login cookie across iterations (k6 clears it after each by default)
  scenarios: {
    change: { executor: "constant-vus", vus: Number(__ENV.VUS || 20), duration: __ENV.DURATION || "2m" },
  },
  thresholds: {
    "accept_outcome{result:error}": ["count==0"],
    "accept_outcome{result:no_proposal}": ["count<5"],
    // always pass: they make k6 report the count of each outcome
    "accept_outcome{result:accepted}": ["count>=0"],
    "accept_outcome{result:stale}": ["count>=0"],
    "accept_outcome{result:impossible}": ["count>=0"],
  },
  summaryTrendStats: ["avg", "min", "med", "p(90)", "p(95)", "p(99)", "max"],
};

export function setup() {
  setFake({ mode: "none", delay_ms: Number(__ENV.MODEL_DELAY_MS || 0), tokens_per_s: 0 });
}

export default function () {
  ensureLogin();
  const start = Date.now();
  const hours = __ITER % 2 === 0 ? 2 : 1;
  const { events } = chatTurn(`Can I do only ${hours} hours on weekdays from now on?`);
  const proposal = events.find((e) => e.event === "proposal");
  if (!proposal) {
    outcome.add(1, { result: "no_proposal" });
    sleep(2);
    return;
  }
  if (proposal.data.status !== "pending") {
    // "impossible": the change can't meet the goal, and the card offers ways out instead; nothing to accept
    outcome.add(1, { result: proposal.data.status });
    sleep(2);
    return;
  }
  const r = http.post(`${BASE}/api/me/proposals/${proposal.data.id}`, JSON.stringify({ accept: true }), {
    ...JSON_H,
    tags: { name: "POST /api/me/proposals/{id}" },
  });
  let result = "error";
  if (r.status === 200 && r.json("status") === "accepted") result = "accepted";
  else if (r.status === 409 && /stale|roadmap changed|no longer passes/.test(r.body)) result = "stale";
  if (result === "error" && errorsShown++ < 3) console.warn(`accept ${proposal.data.id}: ${r.status} ${String(r.body).slice(0, 200)}`);
  outcome.add(1, { result });
  check(r, { "accepted or stale": () => result !== "error" });
  check(http.get(`${BASE}/api/me/plan`, { tags: { name: "GET /api/me/plan" } }), { "plan 200": (x) => x.status === 200 });
  flowMs.add(Date.now() - start);
  sleep(3 + Math.random() * 3);
}

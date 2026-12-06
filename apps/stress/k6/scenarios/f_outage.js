// F2 / F3 the model failing while students use the app. MODE=refuse (the provider refuses connections) or
// MODE=timeout (it never answers, so each turn waits LLM_TIMEOUT_S). Meanwhile other students load pages.
// Pass: every chat turn ends with the buddy's error ("...Your roadmap is unaffected; try again."), never a 500 or a
// hang past the timeout, and page loads keep working (their p95 is reported to compare with L1).
import { check, sleep } from "k6";
import { Rate, Trend } from "k6/metrics";
import { chatTurn, ensureLogin, loadPages, resetFake, setFake } from "../lib/common.js";

const graceful = new Rate("chat_failed_gracefully");
const turnMs = new Trend("chat_turn_ms", true);
let shown = 0;

export const options = {
  noCookiesReset: true,
  scenarios: {
    chat: { executor: "constant-vus", vus: Number(__ENV.CHAT_VUS || 5), duration: __ENV.DURATION || "2m", exec: "chat" },
    pages: { executor: "constant-vus", vus: Number(__ENV.PAGE_VUS || 10), duration: __ENV.DURATION || "2m", exec: "pages" },
  },
  thresholds: {
    chat_failed_gracefully: ["rate==1.0"],
    "http_req_failed{scenario:pages}": ["rate<0.001"],
    "http_req_duration{scenario:pages}": ["p(95)<2000"],
  },
  summaryTrendStats: ["avg", "min", "med", "p(90)", "p(95)", "p(99)", "max"],
};

export function setup() {
  setFake({ mode: __ENV.MODE || "refuse", delay_ms: 0 });
}

export function teardown() {
  resetFake();
}

export function chat() {
  ensureLogin();
  const { res, events } = chatTurn("How is my week looking?");
  const last = events[events.length - 1];
  const error = events.find((e) => e.event === "error");
  const ok = res.status === 200 && !!error && /Your roadmap is unaffected/.test(String(error.data)) && last && last.event !== "done";
  if (!ok && shown++ < 4) console.warn(`turn: ${res.status} ${res.error || ""} ${JSON.stringify(events).slice(0, 300)}`);
  graceful.add(ok);
  turnMs.add(res.timings.duration);
  check(res, { "turn ends with the buddy's error": () => ok });
  // not exactly 5 s: uvicorn closes an idle connection after 5 s, and k6 would race it reusing that connection
  sleep(2 + Math.random());
}

export function pages() {
  ensureLogin();
  loadPages();
  sleep(1 + Math.random() * 2);
}

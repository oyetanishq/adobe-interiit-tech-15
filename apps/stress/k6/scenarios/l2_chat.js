// L2 / L3 chat turns: VUS students talking to the buddy at once, each sending a message every 10-20 s.
// The fake model answers at once (L2, MODEL_DELAY_MS=0: the turn time is our own overhead) or like a real provider
// (L3: MODEL_DELAY_MS=1500, TOKENS_PER_S=60). Each turn is checked to stream text and end in `done`.
import { check, sleep } from "k6";
import { Rate, Trend } from "k6/metrics";
import { chatTurn, ensureLogin, setFake } from "../lib/common.js";

const turnMs = new Trend("chat_turn_ms", true);
const turnOk = new Rate("chat_turn_ok");
const clarified = new Rate("chat_turn_clarify");

// One level per run, like L1; `make l2` runs 5, 20, 50 and 100
export const options = {
  noCookiesReset: true, // keep the login cookie across iterations (k6 clears it after each by default)
  scenarios: {
    chat: {
      executor: "ramping-vus",
      startVUs: 1,
      stages: [{ duration: "15s", target: Number(__ENV.VUS || 20) }, { duration: __ENV.DURATION || "60s", target: Number(__ENV.VUS || 20) }],
      gracefulRampDown: "120s",
    },
  },
  thresholds: { chat_turn_ok: ["rate>0.99"] },
  summaryTrendStats: ["avg", "min", "med", "p(90)", "p(95)", "p(99)", "max"],
};

const MESSAGES = [
  "How is my week looking?",
  "What should I study next?",
  "Which topics am I weak in right now?",
  "Am I on track for my goal?",
  "What did I finish yesterday?",
];

export function setup() {
  setFake({ mode: "none", delay_ms: Number(__ENV.MODEL_DELAY_MS || 0), tokens_per_s: Number(__ENV.TOKENS_PER_S || 0) });
}

export default function () {
  ensureLogin();
  const { res, events } = chatTurn(MESSAGES[Math.floor(Math.random() * MESSAGES.length)]);
  const done = events.length > 0 && events[events.length - 1].event === "done";
  const ok = res.status === 200 && done && !events.some((e) => e.event === "error");
  check(res, { "chat turn ends in done": () => ok });
  turnOk.add(ok);
  clarified.add(events.some((e) => e.event === "clarify"));
  if (ok) turnMs.add(res.timings.duration);
  sleep(10 + Math.random() * 10);
}

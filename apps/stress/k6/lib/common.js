// Shared by every k6 scenario: where the stack is, the seeded students, logging in, the page loads a visit makes,
// and reading a chat turn's server-sent events. docs/stress-testing/README.md has the plan.
import http from "k6/http";
import { check, fail } from "k6";

export const BASE = __ENV.BASE_URL || "http://127.0.0.1:18080";
export const FAKE = __ENV.FAKE_URL || "http://127.0.0.1:19000";
const PASSWORD = __ENV.STUDENT_PASSWORD || "student123";
export const JSON_H = { headers: { "Content-Type": "application/json" } };

// Onboarded students with a roadmap, written by `make users` from the stack's database
const USERS = JSON.parse(open("../users.json"));

export function userFor(vu) {
  return USERS[(vu - 1) % USERS.length];
}

let loggedIn = false;

// Each virtual user logs in once, on its first iteration, and keeps the session cookie in its own jar
export function ensureLogin() {
  if (loggedIn) return;
  const u = userFor(__VU);
  const r = http.post(`${BASE}/api/auth/login`, JSON.stringify({ email: u.email, password: PASSWORD }), {
    ...JSON_H,
    tags: { name: "POST /api/auth/login" },
  });
  if (!check(r, { "login 200": (x) => x.status === 200 })) fail(`login failed for ${u.email}: ${r.status} ${r.body}`);
  loggedIn = true;
}

// What the web app loads when a student opens it: the shell, Home (dashboard + today), the roadmap, the bell, My Buddy
export const PAGE_LOADS = [
  "/api/auth/me",
  "/api/me/dashboard",
  "/api/me/today",
  "/api/me/plan",
  "/api/me/notifications",
  "/api/me/chat",
];

export function loadPages() {
  const res = http.batch(PAGE_LOADS.map((p) => ["GET", `${BASE}${p}`, null, { tags: { name: `GET ${p}` } }]));
  res.forEach((r, i) => check(r, { [`${PAGE_LOADS[i]} 200`]: (x) => x.status === 200 }));
  return res;
}

// A chat turn: the whole SSE stream arrives in the body once the turn ends (k6 waits for it)
export function chatTurn(message) {
  const r = http.post(`${BASE}/api/me/chat`, JSON.stringify({ message }), {
    ...JSON_H,
    timeout: "180s",
    tags: { name: "POST /api/me/chat" },
  });
  return { res: r, events: r.status === 200 ? parseSse(r.body) : [] };
}

export function parseSse(body) {
  const out = [];
  for (const block of String(body || "").split("\n\n")) {
    let event = "message";
    const data = [];
    for (const line of block.split("\n")) {
      if (line.startsWith("event:")) event = line.slice(6).trim();
      else if (line.startsWith("data:")) data.push(line.slice(5).trim());
    }
    if (!data.length) continue;
    let parsed = data.join("\n");
    try {
      parsed = JSON.parse(parsed);
    } catch (_) {
      /* keep the text */
    }
    out.push({ event, data: parsed });
  }
  return out;
}

export function setFake(settings) {
  const r = http.post(`${FAKE}/_control`, JSON.stringify(settings), JSON_H);
  if (r.status !== 200) fail(`could not set the fake model: ${r.status}`);
}

export function resetFake() {
  http.post(`${FAKE}/_reset`, "{}", JSON_H);
}

export function fakeStats() {
  return JSON.parse(http.get(`${FAKE}/_stats`).body);
}

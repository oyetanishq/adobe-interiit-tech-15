// M1 MCP rate limit: one assistant token, 80 calls inside one minute. Calls 1-60 must be served, 61-80 refused
// with 429 and Retry-After. The limit counts per calendar minute, so the burst starts just after a minute begins.
import http from "k6/http";
import { check, sleep } from "k6";
import { Counter } from "k6/metrics";
import { BASE, JSON_H, userFor } from "../lib/common.js";

const served = new Counter("mcp_served");
const refused = new Counter("mcp_refused");
const other = new Counter("mcp_other");

const CALLS = Number(__ENV.CALLS || 80);
export const options = {
  vus: 1,
  iterations: 1,
  thresholds: {
    mcp_served: [`count==${Math.min(CALLS, 60)}`],
    mcp_refused: [`count==${Math.max(CALLS - 60, 0)}`],
    mcp_other: ["count==0"],
  },
};

function loginCookie() {
  const u = userFor(17); // a student the other tests leave alone
  const r = http.post(`${BASE}/api/auth/login`, JSON.stringify({ email: u.email, password: __ENV.STUDENT_PASSWORD || "student123" }), JSON_H);
  return { Cookie: `lb_session=${r.cookies.lb_session[0].value}` };
}

export function setup() {
  const cookie = loginCookie();
  const r = http.post(`${BASE}/api/me/mcp-tokens`, JSON.stringify({ name: "stress test" }), { headers: { ...JSON_H.headers, ...cookie } });
  check(r, { "token made": (x) => x.status === 201 });
  return { cookie, id: r.json("id"), token: r.json("token") };
}

export default function (data) {
  sleep(61 - (Date.now() / 1000) % 60); // start at second 1 of the next minute
  const headers = {
    Authorization: `Bearer ${data.token}`,
    "Content-Type": "application/json",
    Accept: "application/json, text/event-stream",
  };
  for (let i = 0; i < CALLS; i++) {
    const r = http.post(`${BASE}/mcp`, JSON.stringify({ jsonrpc: "2.0", id: i + 1, method: "tools/list", params: {} }), {
      headers,
      tags: { name: "POST /mcp" },
      responseCallback: http.expectedStatuses(200, 429),
    });
    if (r.status === 200) served.add(1);
    else if (r.status === 429 && r.headers["Retry-After"] === "60") refused.add(1);
    else {
      other.add(1);
      console.warn(`call ${i + 1}: ${r.status} ${String(r.body).slice(0, 160)}`);
    }
    check(r, { "served until 60, then 429": (x) => (i < 60 ? x.status === 200 : x.status === 429) });
    sleep(0.2);
  }
}

export function teardown(data) {
  http.del(`${BASE}/api/me/mcp-tokens/${data.id}`, null, { headers: data.cookie });
}

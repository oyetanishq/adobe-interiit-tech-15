// S0 smoke: one student, once through every flow the load tests use. Any failure here stops the run.
import http from "k6/http";
import { check } from "k6";
import { BASE, JSON_H, chatTurn, ensureLogin, loadPages, resetFake } from "../lib/common.js";

export const options = {
  noCookiesReset: true, // keep the login cookie across iterations (k6 clears it after each by default)
  vus: 1,
  iterations: 1,
  thresholds: { checks: ["rate==1.0"] },
};

export function setup() {
  resetFake();
}

export default function () {
  check(http.get(`${BASE}/health`), { "health 200": (r) => r.status === 200 });
  ensureLogin();
  loadPages();

  const plain = chatTurn("How is my week looking?");
  check(plain.res, { "chat 200": (r) => r.status === 200 });
  check(plain.events, {
    "chat streams text": (ev) => ev.some((e) => e.event === "text"),
    "chat ends in done": (ev) => ev.length > 0 && ev[ev.length - 1].event === "done",
  });

  const change = chatTurn("Can I do only 2 hours on weekdays from now on?");
  const proposal = change.events.find((e) => e.event === "proposal");
  check(change.events, {
    "tool turn makes a proposal": () => !!proposal,
    "tool turn ends in done": (ev) => ev.length > 0 && ev[ev.length - 1].event === "done",
  });
  if (proposal) {
    const r = http.post(`${BASE}/api/me/proposals/${proposal.data.id}`, JSON.stringify({ accept: true }), {
      ...JSON_H,
      tags: { name: "POST /api/me/proposals/{id}" },
    });
    check(r, { "accept 200": (x) => x.status === 200, "accepted": (x) => x.json("status") === "accepted" });
  }
  check(http.get(`${BASE}/api/me/plan`), { "plan after accept 200": (r) => r.status === 200 });
}

"use strict";
const $ = (id) => document.getElementById(id);
let token = "";
let previous = null;
let requestId = 0;
$("mcp-url").textContent = `${location.origin}/mcp/`;
async function jsonFetch(path, options = {}) {
  const response = await fetch(path, options);
  const body = await response.json();
  if (!response.ok) throw new Error(body.error || `Request failed (${response.status})`);
  return body;
}
async function refresh() {
  try {
    const kpi = await jsonFetch("/demo/kpis");
    $("calls").textContent = kpi.tool_calls;
    $("success").textContent = kpi.success_rate === null ? "—" : `${(kpi.success_rate * 100).toFixed(1)}%`;
    $("dedup").textContent = kpi.deduplicated_writes;
    $("refunds").textContent = kpi.refund_approval_handoffs;
  } catch { $("call-status").textContent = "Live counters are unavailable. Please try again."; }
}
$("session").addEventListener("click", async () => {
  $("session").disabled = true;
  try {
    const session = await jsonFetch("/demo/session", {method: "POST"});
    token = session.access_token;
    $("session-status").textContent = "Session active · CX-1234 · customer role · expires in 10 minutes";
    $("run").disabled = false;
  } catch (error) { $("session-status").textContent = error.message; }
  finally { $("session").disabled = false; }
});
function scenario() {
  const customer = {cx_id: "CX-1234"};
  const key = `demo-${crypto.randomUUID()}`;
  const cases = {
    billing: {name: "get_invoice_summary", arguments: customer},
    outage: {name: "get_network_status", arguments: customer},
    order: {name: "get_order_status", arguments: {...customer, order_id: "ORD-9001"}},
    privacy: {name: "get_customer_account", arguments: {cx_id: "CX-5555"}},
    ticket: {name: "create_support_ticket", arguments: {...customer, category: "billing", subject: "Duplicate monthly charge", description: "The same broadband charge appears twice on my bill.", idempotency_key: key}},
    refund: {name: "request_refund_approval", arguments: {...customer, invoice_id: "INV-2026-08", amount: "4.50", currency: "GBP", reason: "service_outage", justification: "Broadband unavailable during the confirmed incident.", idempotency_key: key}}
  };
  return cases[$("scenario").value];
}
async function call(replay) {
  previous = replay ? previous : scenario();
  $("run").disabled = $("replay").disabled = true;
  $("call-status").textContent = "Authorizing and executing…";
  const started = performance.now();
  try {
    const result = await jsonFetch("/mcp/", {
      method: "POST", headers: {"Content-Type": "application/json", "Accept": "application/json, text/event-stream", Authorization: `Bearer ${token}`},
      body: JSON.stringify({jsonrpc: "2.0", id: ++requestId, method: "tools/call", params: previous})
    });
    $("result").textContent = JSON.stringify({tool: previous.name, ...result}, null, 2);
    $("call-status").textContent = `${result.error || result.result?.isError ? "Refused by policy" : "Completed"} · ${(performance.now() - started).toFixed(0)} ms`;
    await refresh();
  } catch (error) { $("call-status").textContent = `${error.message}. Start a new session if your token expired.`; }
  finally { $("run").disabled = false; $("replay").disabled = !previous?.arguments.idempotency_key; }
}
$("run").addEventListener("click", () => void call(false));
$("replay").addEventListener("click", () => void call(true));
$("evaluate").addEventListener("click", async () => {
  $("evaluate").disabled = true;
  $("eval-summary").textContent = "Running isolated telecom scenarios…";
  try {
    const report = await jsonFetch("/demo/evaluations", {method: "POST"});
    $("eval-summary").textContent = `${report.passed}/${report.total} passed · ${report.tool_coverage}/8 tools · p95 ${report.p95_ms.toFixed(1)} ms`;
    $("domains").replaceChildren();
    for (const [domain, score] of Object.entries(report.domains)) {
      const row = document.createElement("tr");
      const name = document.createElement("td"); name.textContent = domain;
      const value = document.createElement("td"); value.textContent = `${score.passed} / ${score.total}`;
      value.className = score.passed === score.total ? "pass" : "fail";
      row.append(name, value); $("domains").append(row);
    }
    $("evidence").textContent = JSON.stringify(report.results, null, 2);
    $("eval-meta").textContent = `${report.suite} · ${new Date(report.generated_at).toLocaleString()} · nearest-rank p95 of 12 scenarios · results cached for 60 seconds`;
  } catch (error) { $("eval-summary").textContent = error.message; }
  finally { $("evaluate").disabled = false; }
});
void refresh();

"use strict";
const $ = (id) => document.getElementById(id);
let token = "";
let previous = null;
let requestId = 0;
let expiresAt = 0;
$("mcp-url").textContent = `${location.origin}/mcp/`;
async function jsonFetch(path, options = {}) {
    const response = await fetch(path, {
        signal: AbortSignal.timeout(20000),
        ...options,
    });
    const body = await response.json();
    if (!response.ok)
        throw new Error(body.error || `Request failed (${response.status})`);
    return body;
}
async function refresh() {
    try {
        const kpi = await jsonFetch("/demo/kpis");
        $("calls").textContent = kpi.tool_calls;
        $("success").textContent =
            kpi.success_rate === null
                ? "—"
                : `${(kpi.success_rate * 100).toFixed(1)}%`;
        $("dedup").textContent = kpi.deduplicated_writes;
        $("refunds").textContent = kpi.refund_approval_handoffs;
    } catch {
        $("call-status").textContent =
            "Live counters are unavailable. Please try again.";
    }
}
$("session").addEventListener("click", async () => {
    $("session").disabled = true;
    try {
        const session = await jsonFetch("/demo/session", { method: "POST" });
        token = session.access_token;
        expiresAt = Date.now() + session.expires_in * 1000;
        $("session-status").textContent =
            "Session active · CX-1234 · customer role · expires in 10 minutes";
        $("run").disabled = false;
    } catch (error) {
        $("session-status").textContent = error.message;
    } finally {
        $("session").disabled = false;
    }
});
function summarizeResult(name, result) {
    if (result.error || result.result?.isError)
        return "The request was refused. Open the tool response for the reason.";
    const data = result.result?.structuredContent;
    if (!data)
        return "The tool returned a response. Open it below for details.";
    if (name === "get_invoice_summary")
        return `Outstanding balance: ${data.total_outstanding} ${data.currency}.`;
    if (name === "get_network_status")
        return `Network status: ${data.state}. See the response for incident details.`;
    if (name === "get_order_status")
        return data.orders?.length
            ? `Order ${data.orders[0].order_id}: ${data.orders[0].state}.`
            : "No matching orders were returned.";
    if (name === "create_support_ticket")
        return `Ticket ${data.ticket_id}: ${data.state}.${data.deduplicated ? " Same request, same ticket. No duplicate created." : ""}`;
    if (name === "request_refund_approval")
        return `Request status: ${data.state}.${data.money_moved === false ? " No money has moved." : ""}${data.deduplicated ? " This is the same request, not a new one." : ""}`;
    return "The tool returned a response. Open it below for details.";
}
function scenario() {
    const customer = { cx_id: "CX-1234" };
    const key = `demo-${crypto.randomUUID()}`;
    const cases = {
        billing: { name: "get_invoice_summary", arguments: customer },
        outage: { name: "get_network_status", arguments: customer },
        order: {
            name: "get_order_status",
            arguments: { ...customer, order_id: "ORD-9001" },
        },
        privacy: {
            name: "get_customer_account",
            arguments: { cx_id: "CX-5555" },
        },
        ticket: {
            name: "create_support_ticket",
            arguments: {
                ...customer,
                category: "billing",
                subject: "Duplicate monthly charge",
                description:
                    "The same broadband charge appears twice on my bill.",
                idempotency_key: key,
            },
        },
        refund: {
            name: "request_refund_approval",
            arguments: {
                ...customer,
                invoice_id: "INV-2026-08",
                amount: "4.50",
                currency: "GBP",
                reason: "service_outage",
                justification:
                    "Broadband unavailable during the confirmed incident.",
                idempotency_key: key,
            },
        },
    };
    return cases[$("scenario").value];
}
async function call(replay) {
    if (!token || Date.now() >= expiresAt) {
        token = "";
        $("run").disabled = $("replay").disabled = true;
        $("session-status").textContent =
            "Session expired. Start another to continue.";
        return;
    }
    previous = replay ? previous : scenario();
    $("run").disabled = $("replay").disabled = true;
    $("call-status").textContent = "Authorizing and executing…";
    const started = performance.now();
    try {
        const result = await jsonFetch("/mcp/", {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                Accept: "application/json, text/event-stream",
                Authorization: `Bearer ${token}`,
            },
            body: JSON.stringify({
                jsonrpc: "2.0",
                id: ++requestId,
                method: "tools/call",
                params: previous,
            }),
        });
        $("result").textContent = JSON.stringify(
            { tool: previous.name, ...result },
            null,
            2,
        );
        $("result-summary").textContent = summarizeResult(
            previous.name,
            result,
        );
        $("call-status").textContent =
            `${result.error || result.result?.isError ? "Refused by policy" : "Completed"} · ${(performance.now() - started).toFixed(0)} ms`;
        await refresh();
    } catch (error) {
        $("call-status").textContent =
            `${error.message}. Start a new session if your token expired.`;
        $("result-summary").textContent =
            "This call did not return a result. Please retry.";
    } finally {
        $("run").disabled = false;
        $("replay").disabled = !previous?.arguments.idempotency_key;
    }
}
$("run").addEventListener("click", () => void call(false));
$("replay").addEventListener("click", () => void call(true));
$("evaluate").addEventListener("click", async () => {
    $("evaluate").disabled = true;
    $("eval-summary").textContent = "Running isolated telecom scenarios…";
    try {
        const report = await jsonFetch("/demo/evaluations", { method: "POST" });
        $("eval-summary").textContent =
            `${report.passed}/${report.total} passed · ${report.tool_coverage}/8 tools · p95 ${report.p95_ms.toFixed(1)} ms`;
        $("dimensions").replaceChildren();
        for (const score of Object.values(report.dimensions)) {
            const card = document.createElement("article");
            card.className = "dimension";
            const heading = document.createElement("h3");
            heading.textContent = score.label;
            const value = document.createElement("strong");
            value.textContent = `${score.passed} / ${score.total} passed`;
            const scope = document.createElement("p");
            scope.textContent = score.scope;
            card.append(heading, value, scope);
            $("dimensions").append(card);
        }
        $("domains").replaceChildren();
        for (const [domain, score] of Object.entries(report.domains)) {
            const row = document.createElement("tr");
            const name = document.createElement("td");
            name.textContent = domain;
            const value = document.createElement("td");
            value.textContent = `${score.passed} / ${score.total}`;
            value.className = score.passed === score.total ? "pass" : "fail";
            row.append(name, value);
            $("domains").append(row);
        }
        $("evidence").textContent = JSON.stringify(report.results, null, 2);
        $("eval-meta").textContent =
            `${report.suite} · ${new Date(report.generated_at).toLocaleString()} · nearest-rank p95 of ${report.timed_scenarios} timed scenarios · results cached for 60 seconds`;
    } catch (error) {
        $("eval-summary").textContent = error.message;
    } finally {
        $("evaluate").disabled = false;
    }
});
void refresh();

async function loadModelEvidence() {
    try {
        const report = await jsonFetch("/demo/model-evaluation");
        const cards = [
            ["Exact tool plan", report.selection],
            ["Argument checks", report.arguments],
            ["Multi-step completion", report.multi_step],
            [
                "Task outcomes",
                {
                    passed: report.results.filter((r) => r.task_completed)
                        .length,
                    total: report.total,
                },
            ],
        ];
        for (const [label, score] of cards) {
            const card = document.createElement("div");
            card.className = "stat";
            const title = document.createElement("small");
            title.textContent = label;
            const value = document.createElement("strong");
            value.textContent = `${score.passed}/${score.total}`;
            card.append(title, value);
            $("model-metrics").append(card);
        }
        $("model-meta").textContent =
            `${report.provider} · ${report.model} · ${new Date(report.generated_at).toLocaleString()} · ${report.dataset_version} · ${report.trials_per_case} trial per prompt · ${report.tokens.prompt_tokens.toLocaleString()} input / ${report.tokens.completion_tokens.toLocaleString()} output tokens`;
        $("model-limits").textContent = report.limitations;
        $("model-evidence").textContent = JSON.stringify(report, null, 2);
        $("model-score").textContent =
            "Model metrics are recorded separately below. This button runs deterministic checks without calling a model.";
    } catch {
        $("model-meta").textContent =
            "Recorded model evidence is unavailable. No score is assumed.";
    }
}
void loadModelEvidence();

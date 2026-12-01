"use strict";
const element = (id) => document.getElementById(id);
const serverUrl = `${location.origin}/mcp/`;
element("server-url").textContent = serverUrl;
let accessToken = "";
let expiresAt = 0;
let expiryTimer;
let generation = 0;

function clearPass(
    message = "Pass cleared from this page. Remove any saved copy from your AI app too.",
) {
    generation += 1;
    accessToken = "";
    expiresAt = 0;
    clearInterval(expiryTimer);
    element("configuration").value = "Create a configuration to see it here.";
    for (const id of ["copy", "test", "clear"]) element(id).disabled = true;
    element("credential-status").textContent = message;
    element("connection-status").textContent = "";
}
function isCurrent() {
    if (!accessToken) return false;
    if (Date.now() >= expiresAt) {
        clearPass(
            "Pass expired. Create another configuration and update your AI app.",
        );
        return false;
    }
    return true;
}
function updateExpiry() {
    if (!isCurrent()) return;
    const remaining = Math.ceil((expiresAt - Date.now()) / 1000);
    const status = `CX-1234 only · expires in ${Math.ceil(remaining / 60)} minute${remaining > 60 ? "s" : ""}`;
    if (element("credential-status").textContent !== status)
        element("credential-status").textContent = status;
}
element("generate").addEventListener("click", async () => {
    clearPass("Creating a temporary pass…");
    const attempt = generation;
    const requestedAt = Date.now();
    element("generate").disabled = true;
    try {
        const response = await fetch("/demo/session", {
            method: "POST",
            cache: "no-store",
            signal: AbortSignal.timeout(15000),
        });
        const session = await response.json();
        if (!response.ok)
            throw new Error(
                session.error ||
                    `Could not create a pass (${response.status}).`,
            );
        if (generation !== attempt) return;
        if (
            typeof session.access_token !== "string" ||
            !Number.isFinite(session.expires_in) ||
            session.expires_in <= 0
        )
            throw new Error(
                "The server returned an invalid pass. Please retry.",
            );
        accessToken = session.access_token;
        expiresAt = requestedAt + session.expires_in * 1000;
        element("configuration").value = JSON.stringify(
            {
                mcpServers: {
                    telecom: {
                        url: serverUrl,
                        headers: { Authorization: `Bearer ${accessToken}` },
                    },
                },
            },
            null,
            2,
        );
        for (const id of ["copy", "test", "clear"])
            element(id).disabled = false;
        updateExpiry();
        expiryTimer = setInterval(updateExpiry, 1000);
    } catch (error) {
        if (generation === attempt) clearPass(error.message);
    } finally {
        element("generate").disabled = false;
    }
});
element("clear").addEventListener("click", () => clearPass());
element("copy").addEventListener("click", async () => {
    if (!isCurrent()) return;
    const attempt = generation;
    try {
        await navigator.clipboard.writeText(element("configuration").value);
        if (generation === attempt && isCurrent())
            element("connection-status").textContent =
                "Configuration copied. Save it in your AI app as shown in step 3.";
    } catch {
        if (generation !== attempt || !isCurrent()) return;
        element("configuration").focus();
        element("configuration").select();
        element("connection-status").textContent =
            "Clipboard access is unavailable. The configuration is selected; copy it manually.";
    }
});
element("test").addEventListener("click", async () => {
    if (!isCurrent()) return;
    const attempt = generation;
    const headers = {
        "Content-Type": "application/json",
        Accept: "application/json, text/event-stream",
        Authorization: `Bearer ${accessToken}`,
    };
    element("test").disabled = true;
    element("connection-status").textContent =
        "Connecting and checking available tools…";
    async function rpc(body) {
        const response = await fetch("/mcp/", {
            method: "POST",
            headers,
            body: JSON.stringify(body),
            signal: AbortSignal.timeout(15000),
        });
        if (!response.ok)
            throw new Error(
                `Connection failed (${response.status}). See troubleshooting below.`,
            );
        if (response.status === 202) return null;
        const result = await response.json();
        if (result.error)
            throw new Error(
                "The server rejected the MCP request. Please retry.",
            );
        return result.result;
    }
    try {
        const init = await rpc({
            jsonrpc: "2.0",
            id: 1,
            method: "initialize",
            params: {
                protocolVersion: "2025-03-26",
                capabilities: {},
                clientInfo: { name: "telecom-setup-check", version: "1.0" },
            },
        });
        if (!init?.protocolVersion)
            throw new Error("The server did not complete MCP initialization.");
        headers["MCP-Protocol-Version"] = init.protocolVersion;
        await rpc({ jsonrpc: "2.0", method: "notifications/initialized" });
        const catalogue = await rpc({
            jsonrpc: "2.0",
            id: 2,
            method: "tools/list",
        });
        if (!Array.isArray(catalogue?.tools))
            throw new Error("The server did not return a tool catalogue.");
        if (generation === attempt && isCurrent())
            element("connection-status").textContent =
                `${catalogue.tools.length} tools available. The gateway and pass work. Next, save the configuration in your AI app.`;
    } catch (error) {
        if (generation === attempt && isCurrent())
            element("connection-status").textContent =
                error.name === "TimeoutError"
                    ? "The server took too long. Retry once, then check troubleshooting below."
                    : error.message;
    } finally {
        if (generation === attempt && isCurrent())
            element("test").disabled = false;
    }
});
document.addEventListener("visibilitychange", () => {
    if (!document.hidden) updateExpiry();
});
window.addEventListener("pagehide", () => clearPass());

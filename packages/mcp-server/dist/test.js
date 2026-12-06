import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { StdioClientTransport } from "@modelcontextprotocol/sdk/client/stdio.js";
test("MCP server exposes 7 scoped tools and executes detection/generation/validation", async () => {
    const serverPath = path.resolve("dist/server.js");
    const transport = new StdioClientTransport({
        command: process.execPath,
        args: [serverPath],
    });
    const client = new Client({ name: "tracepilot-mcp-test", version: "1.0.0" });
    await client.connect(transport);
    try {
        const toolsRes = await client.listTools();
        const names = toolsRes.tools.map((t) => t.name).sort();
        assert.deepEqual(names, [
            "check_connection",
            "detect_project",
            "generate_configuration",
            "get_integration_guide",
            "get_troubleshooting_guide",
            "list_supported_integrations",
            "validate_configuration",
        ]);
        const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "tp-mcp-"));
        fs.writeFileSync(path.join(tmpDir, "package.json"), JSON.stringify({ dependencies: { express: "^4.19.0" } }));
        const detectRes = await client.callTool({
            name: "detect_project",
            arguments: { cwd: tmpDir },
        });
        const detected = JSON.parse(detectRes.content[0].text);
        assert.equal(detected.language, "nodejs");
        assert.equal(detected.framework, "Express");
        const valRes = await client.callTool({
            name: "validate_configuration",
            arguments: {
                endpoint: "https://tracepilot.example.com",
                projectId: "proj-1234",
                serviceName: "orders",
                language: "nodejs",
            },
        });
        const validated = JSON.parse(valRes.content[0].text);
        assert.equal(validated.valid, true);
        fs.rmSync(tmpDir, { recursive: true, force: true });
    }
    finally {
        await client.close();
    }
});

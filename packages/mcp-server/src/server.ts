#!/usr/bin/env node
import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { z } from "zod";
import {
  checkConnection,
  detectProject,
  generateConfiguration,
  getIntegrationGuide,
  getTroubleshootingGuide,
  listSupportedIntegrations,
  validateConfiguration,
} from "@tracepilot/integration-core";

export function createTracePilotMcpServer(): McpServer {
  const server = new McpServer({
    name: "tracepilot-mcp",
    version: "1.0.0",
  });

  server.tool(
    "detect_project",
    "Safely detect application language and framework from manifest files (never reads .env secrets or uploads source code).",
    { cwd: z.string().min(1).describe("Absolute path to the local project directory") },
    async ({ cwd }) => ({
      content: [{ type: "text", text: JSON.stringify(detectProject(cwd), null, 2) }],
    })
  );

  server.tool(
    "list_supported_integrations",
    "List supported OpenTelemetry SDKs, frameworks, and Collector options in TracePilot.",
    {},
    async () => ({
      content: [{ type: "text", text: JSON.stringify(listSupportedIntegrations(), null, 2) }],
    })
  );

  server.tool(
    "get_integration_guide",
    "Get step-by-step TracePilot OpenTelemetry setup instructions for a language and framework.",
    {
      language: z.enum(["python", "nodejs", "java", "go", "dotnet"]),
      framework: z.string().optional(),
      method: z.enum(["sdk", "collector", "rest"]).default("sdk"),
    },
    async ({ language, framework, method }) => ({
      content: [
        { type: "text", text: JSON.stringify(getIntegrationGuide(language, framework, method), null, 2) },
      ],
    })
  );

  server.tool(
    "generate_configuration",
    "Generate a configuration plan and file contents without modifying disk. Present the plan to the user for explicit approval before writing files.",
    {
      endpoint: z.string().url(),
      projectId: z.string().min(2),
      serviceName: z.string().min(2),
      environment: z.string().default("production"),
      language: z.enum(["python", "nodejs", "java", "go", "dotnet"]),
      framework: z.string().optional(),
      method: z.enum(["sdk", "collector", "rest"]).default("sdk"),
      deployment: z.enum(["docker", "kubernetes", "linux_vm", "aws", "azure"]).default("docker"),
    },
    async (args) => ({
      content: [{ type: "text", text: JSON.stringify(generateConfiguration(args), null, 2) }],
    })
  );

  server.tool(
    "validate_configuration",
    "Validate TracePilot endpoint, projectId, serviceName, language, and optional key prefix (never logs or transmits secrets).",
    {
      endpoint: z.string().optional(),
      projectId: z.string().optional(),
      serviceName: z.string().optional(),
      language: z.string().optional(),
      ingestKeyPrefix: z.string().optional(),
    },
    async ({ endpoint, projectId, serviceName, language, ingestKeyPrefix }) => ({
      content: [
        {
          type: "text",
          text: JSON.stringify(
            validateConfiguration({
              endpoint,
              projectId,
              serviceName,
              language,
              ingestKey: ingestKeyPrefix,
            }),
            null,
            2
          ),
        },
      ],
    })
  );

  server.tool(
    "check_connection",
    "Check reachability of TracePilot API /health (and optional project health when accessToken + projectId are provided).",
    {
      endpoint: z.string().url(),
      projectId: z.string().optional(),
      accessToken: z.string().optional(),
    },
    async ({ endpoint, projectId, accessToken }) => ({
      content: [
        {
          type: "text",
          text: JSON.stringify(await checkConnection({ endpoint, projectId, accessToken }), null, 2),
        },
      ],
    })
  );

  server.tool(
    "get_troubleshooting_guide",
    "Get diagnostic causes and resolution steps for an OTLP HTTP status code or integration symptom.",
    { symptom: z.string().min(2) },
    async ({ symptom }) => ({
      content: [{ type: "text", text: JSON.stringify(getTroubleshootingGuide(symptom), null, 2) }],
    })
  );

  return server;
}

async function main(): Promise<void> {
  const server = createTracePilotMcpServer();
  const transport = new StdioServerTransport();
  await server.connect(transport);
}

if (import.meta.url === `file://${process.argv[1]?.replace(/\\/g, "/")}` || process.argv[1]?.endsWith("server.js")) {
  main().catch((err) => {
    console.error("TracePilot MCP server failed:", err);
    process.exit(1);
  });
}

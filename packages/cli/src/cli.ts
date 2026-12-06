#!/usr/bin/env node
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import readline from "node:readline/promises";
import { stdin as input, stdout as output } from "node:process";
import {
  checkConnection,
  detectProject,
  generateConfiguration,
  SupportedLanguage,
  validateConfiguration,
} from "@tracepilot/integration-core";

export const CLI_VERSION = "1.0.0";

interface StoredAuth {
  endpoint: string;
  accessToken: string;
  email: string;
  savedAt: string;
}

function getAuthFilePath(): string {
  const dir = process.env.TRACEPILOT_HOME || path.join(os.homedir(), ".tracepilot");
  return path.join(dir, "credentials.json");
}

function saveAuth(auth: StoredAuth): void {
  const filePath = getAuthFilePath();
  fs.mkdirSync(path.dirname(filePath), { recursive: true, mode: 0o700 });
  fs.writeFileSync(filePath, JSON.stringify(auth, null, 2) + "\n", { mode: 0o600 });
}

function loadAuth(): StoredAuth | null {
  const filePath = getAuthFilePath();
  if (!fs.existsSync(filePath)) return null;
  try {
    return JSON.parse(fs.readFileSync(filePath, "utf-8")) as StoredAuth;
  } catch {
    return null;
  }
}

function clearAuth(): boolean {
  const filePath = getAuthFilePath();
  if (fs.existsSync(filePath)) {
    fs.unlinkSync(filePath);
    return true;
  }
  return false;
}

function getFlag(args: string[], name: string): string | undefined {
  const idx = args.indexOf(name);
  if (idx >= 0 && idx + 1 < args.length) return args[idx + 1];
  return undefined;
}

function hasFlag(args: string[], name: string): boolean {
  return args.includes(name);
}

async function promptApproval(question: string): Promise<boolean> {
  const rl = readline.createInterface({ input, output });
  try {
    const ans = (await rl.question(`${question} [y/N]: `)).trim().toLowerCase();
    return ans === "y" || ans === "yes";
  } finally {
    rl.close();
  }
}

async function cmdLogin(args: string[]): Promise<number> {
  const endpoint = (
    getFlag(args, "--endpoint") ||
    process.env.TRACEPILOT_ENDPOINT ||
    "http://localhost:8000"
  ).replace(/\/$/, "");
  let email = getFlag(args, "--email") || "";
  let password = getFlag(args, "--password") || "";

  if (!email || !password) {
    const rl = readline.createInterface({ input, output });
    try {
      if (!email) email = (await rl.question("Email: ")).trim();
      if (!password) password = (await rl.question("Password: ")).trim();
    } finally {
      rl.close();
    }
  }

  const res = await fetch(`${endpoint}/api/v1/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  if (!res.ok) {
    console.error(`Login failed (HTTP ${res.status})`);
    return 1;
  }
  const data = (await res.json()) as { access_token: string };
  saveAuth({ endpoint, accessToken: data.access_token, email, savedAt: new Date().toISOString() });
  console.log(`Authenticated as ${email} against ${endpoint}. Credentials stored securely.`);
  return 0;
}

async function cmdProjectsList(): Promise<number> {
  const auth = loadAuth();
  if (!auth) {
    console.error("Not logged in. Run 'tracepilot login' first.");
    return 1;
  }
  const orgRes = await fetch(`${auth.endpoint}/api/v1/organizations`, {
    headers: { Authorization: `Bearer ${auth.accessToken}` },
  });
  if (!orgRes.ok) {
    console.error(`Failed to list organizations (HTTP ${orgRes.status})`);
    return 1;
  }
  const orgs = (await orgRes.json()) as Array<{ id: string; name: string; role: string }>;
  for (const org of orgs) {
    console.log(`Organization: ${org.name} (${org.id}) [${org.role}]`);
    const projRes = await fetch(
      `${auth.endpoint}/api/v1/organizations/${encodeURIComponent(org.id)}/projects`,
      { headers: { Authorization: `Bearer ${auth.accessToken}` } }
    );
    if (projRes.ok) {
      const projects = (await projRes.json()) as Array<{
        id: string;
        name: string;
        environment: string;
      }>;
      for (const p of projects) {
        console.log(`  - ${p.name} [${p.environment}] id=${p.id}`);
      }
    }
  }
  return 0;
}

async function cmdInit(args: string[]): Promise<number> {
  const cwd = process.cwd();
  const detected = detectProject(cwd);
  const dryRun = hasFlag(args, "--dry-run");
  const autoYes = hasFlag(args, "--yes");

  const auth = loadAuth();
  const endpoint = getFlag(args, "--endpoint") || auth?.endpoint || "http://localhost:8000";
  const projectId = getFlag(args, "--project-id") || "default-project";
  const serviceName = getFlag(args, "--service") || path.basename(cwd);
  const environment = getFlag(args, "--env") || "production";
  const method = (getFlag(args, "--method") as "sdk" | "collector" | "rest") || "sdk";
  const lang = (
    getFlag(args, "--language") ||
    (detected.language === "unknown" ? "python" : detected.language)
  ) as SupportedLanguage;

  console.log(`Detected project: language=${detected.language}, framework=${detected.framework}`);
  const plan = generateConfiguration({
    endpoint,
    projectId,
    serviceName,
    environment,
    language: lang,
    framework: detected.framework,
    method,
  });

  console.log("\nPlanned file changes:");
  for (const f of plan.files) {
    console.log(`  + ${f.relativePath} (${f.description})`);
  }
  console.log(`  + .tracepilot-manifest.json (rollback manifest)`);

  if (dryRun) {
    console.log("\n[dry-run] No files were modified.");
    return 0;
  }

  const approved = autoYes || (await promptApproval("\nApply these configuration changes?"));
  if (!approved) {
    console.log("Aborted by user. No files were modified.");
    return 1;
  }

  const written: string[] = [];
  for (const f of plan.files) {
    fs.writeFileSync(path.join(cwd, f.relativePath), f.content, "utf-8");
    written.push(f.relativePath);
  }
  fs.writeFileSync(
    path.join(cwd, ".tracepilot-manifest.json"),
    JSON.stringify({ createdAt: new Date().toISOString(), files: written }, null, 2) + "\n",
    "utf-8"
  );
  console.log("Configuration files written. Run 'tracepilot config validate' to verify.");
  return 0;
}

function cmdConfigValidate(): number {
  const cfgPath = path.join(process.cwd(), ".tracepilot.json");
  if (!fs.existsSync(cfgPath)) {
    console.error("No .tracepilot.json found in current directory. Run 'tracepilot init' first.");
    return 1;
  }
  const raw = JSON.parse(fs.readFileSync(cfgPath, "utf-8")) as Record<string, string>;
  const result = validateConfiguration({
    endpoint: raw.endpoint,
    projectId: raw.projectId,
    serviceName: raw.serviceName,
    language: raw.language,
    ingestKey: process.env.TRACEPILOT_INGEST_KEY,
  });
  for (const w of result.warnings) console.warn(`WARN: ${w}`);
  for (const e of result.errors) console.error(`ERROR: ${e}`);
  if (result.valid) {
    console.log("Configuration is valid.");
    return 0;
  }
  return 1;
}

async function cmdStatusOrConnect(args: string[]): Promise<number> {
  const auth = loadAuth();
  const cfgPath = path.join(process.cwd(), ".tracepilot.json");
  const cfg = fs.existsSync(cfgPath)
    ? (JSON.parse(fs.readFileSync(cfgPath, "utf-8")) as { endpoint?: string; projectId?: string })
    : {};
  const endpoint = getFlag(args, "--endpoint") || cfg.endpoint || auth?.endpoint || "http://localhost:8000";
  const projectId = getFlag(args, "--project-id") || cfg.projectId;
  const res = await checkConnection({
    endpoint,
    accessToken: auth?.accessToken,
    projectId,
  });
  console.log(`Reachable: ${res.reachable} | Connected: ${res.connected ?? "N/A"} | ${res.detail}`);
  return res.reachable ? 0 : 1;
}

async function cmdDoctor(args: string[]): Promise<number> {
  console.log("Running TracePilot diagnostics...");
  const detected = detectProject(process.cwd());
  console.log(`- Project: ${detected.language} (${detected.framework})`);
  const cfgOk = fs.existsSync(path.join(process.cwd(), ".tracepilot.json"))
    ? cmdConfigValidate() === 0
    : false;
  if (!cfgOk) console.log("- Config: .tracepilot.json missing or invalid");
  const connOk = (await cmdStatusOrConnect(args)) === 0;
  return connOk ? 0 : 1;
}

async function cmdCredentialsRotate(args: string[]): Promise<number> {
  const auth = loadAuth();
  const projectId = getFlag(args, "--project-id");
  const credId = getFlag(args, "--credential-id");
  if (!auth || !projectId || !credId) {
    console.error("Usage: tracepilot credentials rotate --project-id <id> --credential-id <id>");
    return 1;
  }
  const res = await fetch(
    `${auth.endpoint}/api/v1/projects/${encodeURIComponent(projectId)}/credentials/${encodeURIComponent(credId)}/rotate`,
    {
      method: "POST",
      headers: { Authorization: `Bearer ${auth.accessToken}`, "Content-Type": "application/json" },
      body: JSON.stringify({ expires_in_days: 90 }),
    }
  );
  if (!res.ok) {
    console.error(`Rotation failed (HTTP ${res.status})`);
    return 1;
  }
  const data = (await res.json()) as { key_prefix: string; plaintext_token: string };
  console.log(`Rotated credential (${data.key_prefix}...). New token (shown once):`);
  console.log(data.plaintext_token);
  return 0;
}

function cmdUninstall(): number {
  const cwd = process.cwd();
  const manifestPath = path.join(cwd, ".tracepilot-manifest.json");
  if (fs.existsSync(manifestPath)) {
    const manifest = JSON.parse(fs.readFileSync(manifestPath, "utf-8")) as { files?: string[] };
    for (const rel of manifest.files ?? []) {
      const target = path.join(cwd, rel);
      if (fs.existsSync(target)) {
        fs.unlinkSync(target);
        console.log(`Removed ${rel}`);
      }
    }
    fs.unlinkSync(manifestPath);
    console.log("Removed .tracepilot-manifest.json");
  }
  if (clearAuth()) {
    console.log("Cleared local credentials.");
  }
  return 0;
}

export async function runCli(argv: string[]): Promise<number> {
  if (argv.includes("--version") || argv.includes("-v")) {
    console.log(`@tracepilot/cli v${CLI_VERSION}`);
    return 0;
  }
  const [cmd, sub, ...rest] = argv;
  if (!cmd || cmd === "--help" || cmd === "-h") {
    console.log(
      "Usage: tracepilot <login|logout|projects list|init|connect|status|doctor|config validate|credentials rotate|uninstall> [--version]"
    );
    return 0;
  }
  if (cmd === "login") return cmdLogin([sub, ...rest].filter(Boolean));
  if (cmd === "logout") {
    console.log(clearAuth() ? "Logged out and removed local credentials." : "No credentials found.");
    return 0;
  }
  if (cmd === "projects" && sub === "list") return cmdProjectsList();
  if (cmd === "init") return cmdInit([sub, ...rest].filter(Boolean));
  if (cmd === "connect" || cmd === "status") return cmdStatusOrConnect([sub, ...rest].filter(Boolean));
  if (cmd === "doctor") return cmdDoctor([sub, ...rest].filter(Boolean));
  if (cmd === "config" && sub === "validate") return cmdConfigValidate();
  if (cmd === "credentials" && sub === "rotate") return cmdCredentialsRotate(rest);
  if (cmd === "uninstall") return cmdUninstall();

  console.error(`Unknown command: ${argv.join(" ")}`);
  return 1;
}

if (import.meta.url === `file://${process.argv[1]?.replace(/\\/g, "/")}` || process.argv[1]?.endsWith("cli.js")) {
  runCli(process.argv.slice(2)).then((code) => process.exit(code));
}

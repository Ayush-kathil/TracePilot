import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { detectProject, generateConfiguration, getTroubleshootingGuide, listSupportedIntegrations, validateConfiguration, } from "./index.js";
test("detectProject identifies Python FastAPI without reading .env", () => {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), "tp-py-"));
    fs.writeFileSync(path.join(dir, "requirements.txt"), "fastapi==0.115.0\nuvicorn\n");
    fs.writeFileSync(path.join(dir, ".env"), "SECRET_KEY=must-never-be-read\n");
    const res = detectProject(dir);
    assert.equal(res.language, "python");
    assert.equal(res.framework, "FastAPI");
    assert.ok(!res.evidenceFiles.includes(".env"));
    fs.rmSync(dir, { recursive: true, force: true });
});
test("generateConfiguration and validateConfiguration work together", () => {
    const catalog = listSupportedIntegrations();
    assert.ok(catalog.length >= 5);
    const cfg = generateConfiguration({
        endpoint: "https://tracepilot.example.com",
        projectId: "proj-1234",
        serviceName: "checkout-api",
        environment: "production",
        language: "nodejs",
        framework: "Express",
        method: "collector",
    });
    assert.equal(cfg.files.length, 3);
    assert.ok(cfg.files.some((f) => f.relativePath === "otel-collector-config.yaml"));
    const valid = validateConfiguration({
        endpoint: "https://tracepilot.example.com",
        projectId: "proj-1234",
        serviceName: "checkout-api",
        language: "nodejs",
        ingestKey: "tp_ing_validprefix",
    });
    assert.equal(valid.valid, true);
    const invalid = validateConfiguration({
        endpoint: "ftp://bad",
        projectId: "x",
        serviceName: "",
        ingestKey: "bad_prefix",
    });
    assert.equal(invalid.valid, false);
    assert.ok(invalid.errors.length >= 3);
    const guide = getTroubleshootingGuide("401 unauthorized");
    assert.ok(guide.actions.length >= 1);
});

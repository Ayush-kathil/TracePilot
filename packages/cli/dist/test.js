import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { CLI_VERSION, runCli } from "./cli.js";
test("CLI --version, init --dry-run, init --yes, config validate, and uninstall", async () => {
    assert.equal(await runCli(["--version"]), 0);
    assert.ok(CLI_VERSION.startsWith("1."));
    const origCwd = process.cwd();
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), "tp-cli-"));
    fs.writeFileSync(path.join(dir, "requirements.txt"), "fastapi\n");
    process.chdir(dir);
    try {
        // Dry-run must not write files
        assert.equal(await runCli(["init", "--dry-run", "--project-id", "proj-abc"]), 0);
        assert.equal(fs.existsSync(path.join(dir, ".tracepilot.json")), false);
        // Approved init writes config & manifest
        assert.equal(await runCli(["init", "--yes", "--project-id", "proj-abc"]), 0);
        assert.equal(fs.existsSync(path.join(dir, ".tracepilot.json")), true);
        assert.equal(fs.existsSync(path.join(dir, ".tracepilot-manifest.json")), true);
        // Validate succeeds
        assert.equal(await runCli(["config", "validate"]), 0);
        // Uninstall removes generated files cleanly
        assert.equal(await runCli(["uninstall"]), 0);
        assert.equal(fs.existsSync(path.join(dir, ".tracepilot.json")), false);
        assert.equal(fs.existsSync(path.join(dir, ".tracepilot-manifest.json")), false);
    }
    finally {
        process.chdir(origCwd);
        fs.rmSync(dir, { recursive: true, force: true });
    }
});

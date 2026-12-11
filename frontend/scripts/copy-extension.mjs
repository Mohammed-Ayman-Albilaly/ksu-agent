// Runs before `next build` (npm's prebuild hook): packs the Chrome extension from the
// same commit and copies the zip to public/downloads/, so the site always offers the
// extension that matches it. Run `npm run prebuild` once to get the file in local dev.
//
// A failed extension build fails the site's build: a stale or missing download is
// never shipped silently. The zip is generated, not tracked (see .gitignore).

import { execSync } from "node:child_process";
import { copyFileSync, mkdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const frontend = join(dirname(fileURLToPath(import.meta.url)), "..");
const extension = join(frontend, "..", "extension");
const zip = join(extension, "release", "ksu-agent-extension.zip");
const target = join(frontend, "public", "downloads", "ksu-agent-extension.zip");

execSync("npm run package", { cwd: extension, stdio: "inherit" });

mkdirSync(dirname(target), { recursive: true });
copyFileSync(zip, target);

console.log("copied the extension to public/downloads/ksu-agent-extension.zip");

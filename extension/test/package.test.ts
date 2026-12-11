import { mkdirSync, mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { inflateRawSync } from "node:zlib";
import { describe, expect, it } from "vitest";

// @ts-expect-error -- a plain .mjs script with no type declarations
import { collectFiles, makeZip, packageExtension, zipEntryNames } from "../scripts/package.mjs";

function fakeExtension(): string {
  const root = mkdtempSync(join(tmpdir(), "ksu-ext-"));

  for (const [path, text] of [
    ["manifest.json", '{"key":"abc"}'],
    ["popup.html", "<html></html>"],
    ["popup.css", "body{}"],
    ["dist/background.js", "bg"],
    ["dist/popup.js", "popup"],
    ["dist/content/edugate.js", "edugate"],
    ["dist/content/lms.js", "lms"],
    ["src/background.ts", "not shipped"],
    ["test/x.test.ts", "not shipped"],
    ["node_modules/a/index.js", "not shipped"],
    ["package.json", "not shipped"],
  ]) {
    mkdirSync(join(root, path, ".."), { recursive: true });
    writeFileSync(join(root, path), text);
  }

  return root;
}

describe("package", () => {
  it("packs exactly the files Chrome loads, under one top folder", () => {
    const root = fakeExtension();
    const out = join(root, "release", "ksu-agent-extension.zip");

    packageExtension(root, out);

    expect(zipEntryNames(readFileSync(out)).sort()).toEqual(
      [
        "ksu-agent-extension/dist/background.js",
        "ksu-agent-extension/dist/content/edugate.js",
        "ksu-agent-extension/dist/content/lms.js",
        "ksu-agent-extension/dist/popup.js",
        "ksu-agent-extension/manifest.json",
        "ksu-agent-extension/popup.css",
        "ksu-agent-extension/popup.html",
      ].sort(),
    );
  });

  it("keeps the manifest byte for byte, key included", () => {
    const root = fakeExtension();
    const zip = makeZip([{ name: "m.json", data: Buffer.from('{"key":"abc"}') }]);
    const size = zip.readUInt32LE(18);
    const data = inflateRawSync(zip.subarray(30 + 6, 30 + 6 + size));

    expect(data.toString()).toBe('{"key":"abc"}');
    expect(root).toBeTruthy();
  });

  it("refuses to pack before the build", () => {
    const root = mkdtempSync(join(tmpdir(), "ksu-ext-empty-"));

    writeFileSync(join(root, "manifest.json"), "{}");

    expect(() => collectFiles(root)).toThrow(/run the build first/);
  });
});

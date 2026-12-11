// Packs the built extension into release/ksu-agent-extension.zip, the file the website
// offers for download. Run it with `npm run package`, which builds first.
//
// The zip holds only what Chrome loads (manifest.json, the popup and dist/), inside one
// top folder, so "Load unpacked" on the unzipped folder works as it does on extension/.
// The manifest keeps its "key", so every install gets the same extension ID.
//
// Plain Node (zlib + a small zip writer): no dependency, and it runs the same on macOS,
// Linux and Windows.

import { deflateRawSync } from "node:zlib";
import { mkdirSync, readFileSync, readdirSync, statSync, writeFileSync } from "node:fs";
import { dirname, join, relative, sep } from "node:path";
import { fileURLToPath } from "node:url";

export const TOP_FOLDER = "ksu-agent-extension";
export const INCLUDED = ["manifest.json", "popup.html", "popup.css", "dist"];

// 1 January 1980, the earliest MS-DOS date: a fixed stamp keeps the zip identical for
// identical inputs, and a valid one keeps every unzip tool from complaining.
const DOS_DATE = (0 << 9) | (1 << 5) | 1;

const CRC_TABLE = (() => {
  const table = new Uint32Array(256);

  for (let n = 0; n < 256; n += 1) {
    let c = n;

    for (let k = 0; k < 8; k += 1) {
      c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    }

    table[n] = c >>> 0;
  }

  return table;
})();

function crc32(bytes) {
  let crc = 0xffffffff;

  for (const byte of bytes) {
    crc = CRC_TABLE[(crc ^ byte) & 0xff] ^ (crc >>> 8);
  }

  return (crc ^ 0xffffffff) >>> 0;
}

function walk(path) {
  if (statSync(path).isDirectory()) {
    return readdirSync(path)
      .sort()
      .flatMap((name) => walk(join(path, name)));
  }

  return [path];
}

/** Every file to pack, as zip paths, in a stable order. Throws if one is missing. */
export function collectFiles(root) {
  return INCLUDED.flatMap((entry) => {
    const path = join(root, entry);

    try {
      statSync(path);
    } catch {
      throw new Error(`missing ${entry}: run the build first`);
    }

    return walk(path).map((file) => ({
      file,
      name: `${TOP_FOLDER}/${relative(root, file).split(sep).join("/")}`,
    }));
  });
}

/** A zip archive (deflate, no extra fields) of the given { name, data } entries. */
export function makeZip(entries) {
  const locals = [];
  const centrals = [];
  let offset = 0;

  for (const { name, data } of entries) {
    const nameBytes = Buffer.from(name, "utf8");
    const packed = deflateRawSync(data);
    const crc = crc32(data);

    const local = Buffer.alloc(30);
    local.writeUInt32LE(0x04034b50, 0);
    local.writeUInt16LE(20, 4);
    local.writeUInt16LE(0x0800, 6);
    local.writeUInt16LE(8, 8);
    local.writeUInt16LE(0, 10);
    local.writeUInt16LE(DOS_DATE, 12);
    local.writeUInt32LE(crc, 14);
    local.writeUInt32LE(packed.length, 18);
    local.writeUInt32LE(data.length, 22);
    local.writeUInt16LE(nameBytes.length, 26);
    local.writeUInt16LE(0, 28);

    const central = Buffer.alloc(46);
    central.writeUInt32LE(0x02014b50, 0);
    central.writeUInt16LE(20, 4);
    central.writeUInt16LE(20, 6);
    central.writeUInt16LE(0x0800, 8);
    central.writeUInt16LE(8, 10);
    central.writeUInt16LE(0, 12);
    central.writeUInt16LE(DOS_DATE, 14);
    central.writeUInt32LE(crc, 16);
    central.writeUInt32LE(packed.length, 20);
    central.writeUInt32LE(data.length, 24);
    central.writeUInt16LE(nameBytes.length, 28);
    central.writeUInt32LE(offset, 42);

    locals.push(local, nameBytes, packed);
    centrals.push(central, nameBytes);
    offset += local.length + nameBytes.length + packed.length;
  }

  const centralSize = centrals.reduce((size, part) => size + part.length, 0);
  const end = Buffer.alloc(22);
  end.writeUInt32LE(0x06054b50, 0);
  end.writeUInt16LE(entries.length, 8);
  end.writeUInt16LE(entries.length, 10);
  end.writeUInt32LE(centralSize, 12);
  end.writeUInt32LE(offset, 16);

  return Buffer.concat([...locals, ...centrals, end]);
}

/** The entry names of a zip made by makeZip, read from its central directory. */
export function zipEntryNames(zip) {
  const end = zip.length - 22;
  const count = zip.readUInt16LE(end + 10);
  let at = zip.readUInt32LE(end + 16);
  const names = [];

  for (let i = 0; i < count; i += 1) {
    const length = zip.readUInt16LE(at + 28);
    names.push(zip.toString("utf8", at + 46, at + 46 + length));
    at += 46 + length;
  }

  return names;
}

export function packageExtension(root, outFile) {
  const entries = collectFiles(root).map(({ file, name }) => ({
    name,
    data: readFileSync(file),
  }));

  mkdirSync(dirname(outFile), { recursive: true });
  writeFileSync(outFile, makeZip(entries));

  return entries.map((entry) => entry.name);
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const root = join(dirname(fileURLToPath(import.meta.url)), "..");
  const out = join(root, "release", "ksu-agent-extension.zip");
  const names = packageExtension(root, out);

  console.log(`packed ${names.length} files into ${relative(process.cwd(), out)}`);
}

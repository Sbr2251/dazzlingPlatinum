/**
 * Dazzling Platinum — Rage Shake -> GitHub Issues Relay (Cloudflare Worker)
 *
 * Zero-dependency ES module Worker:
 *   GET  /health  -> {"ok": true}
 *   POST /report  -> validates token + PKZIP mark archive, uploads archive
 *   POST /           (and optional screenshot) to a GitHub Release, and opens
 *                    a formatted GitHub Issue with replay instructions.
 */

const MAX_BODY_BYTES = 10 * 1024 * 1024; // 10 MB
const MAX_MARK_JSON_BYTES = 5 * 1024 * 1024;
const MAX_NOTE_TXT_BYTES = 1 * 1024 * 1024;
const MAX_PICTURE_PNG_BYTES = 10 * 1024 * 1024;
const DEFAULT_GITHUB_REPO = "Sbr2251/dazzlingPlatinum";
const DEFAULT_RELEASE_TAG = "playtest-marks";
const ISSUE_LABEL = "playtest-bug";
const USER_AGENT = "dazzling-platinum-rage-shake-worker";

const textDecoder = new TextDecoder("utf-8", { fatal: false });
const textEncoder = new TextEncoder();

function jsonResponse(payload, status = 200) {
  return new Response(JSON.stringify(payload), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "no-store",
    },
  });
}

/**
 * Constant-time string comparison using SHA-256 digests so neither timing
 * nor length differences leak information about the secret token.
 */
export async function constantTimeEqual(a, b) {
  if (typeof a !== "string" || typeof b !== "string") {
    return false;
  }
  const aBytes = textEncoder.encode(a);
  const bBytes = textEncoder.encode(b);
  const [hashA, hashB] = await Promise.all([
    crypto.subtle.digest("SHA-256", aBytes),
    crypto.subtle.digest("SHA-256", bBytes),
  ]);
  const viewA = new Uint8Array(hashA);
  const viewB = new Uint8Array(hashB);
  let diff = aBytes.length ^ bBytes.length;
  for (let i = 0; i < viewA.length; i++) {
    diff |= viewA[i] ^ viewB[i];
  }
  return diff === 0;
}

export function decodeHeaderValue(raw) {
  if (!raw) return "";
  try {
    return decodeURIComponent(raw).trim();
  } catch {
    return raw.trim();
  }
}

export function sanitizeStamp(folderHeader, now = new Date()) {
  if (folderHeader) {
    const cleaned = folderHeader
      .trim()
      .replace(/[^A-Za-z0-9._-]+/g, "-")
      .replace(/^-+|-+$/g, "")
      .slice(0, 64);
    if (cleaned && !cleaned.includes("..")) {
      return cleaned;
    }
  }
  const pad = (n) => String(n).padStart(2, "0");
  return (
    `${now.getUTCFullYear()}-${pad(now.getUTCMonth() + 1)}-${pad(now.getUTCDate())}_` +
    `${pad(now.getUTCHours())}-${pad(now.getUTCMinutes())}-${pad(now.getUTCSeconds())}`
  );
}

function randomHex(byteCount = 4) {
  const bytes = new Uint8Array(byteCount);
  crypto.getRandomValues(bytes);
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}

function isZipMagic(buf) {
  return (
    buf.byteLength >= 4 &&
    buf[0] === 0x50 &&
    buf[1] === 0x4b &&
    buf[2] === 0x03 &&
    buf[3] === 0x04
  );
}

function isPngMagic(buf) {
  return (
    buf &&
    buf.byteLength >= 8 &&
    buf[0] === 0x89 &&
    buf[1] === 0x50 &&
    buf[2] === 0x4e &&
    buf[3] === 0x47 &&
    buf[4] === 0x0d &&
    buf[5] === 0x0a &&
    buf[6] === 0x1a &&
    buf[7] === 0x0a
  );
}

async function inflateRaw(compressed, maxBytes) {
  const ds = new DecompressionStream("deflate-raw");
  const writer = ds.writable.getWriter();
  const writePromise = writer
    .write(compressed)
    .then(() => writer.close())
    .catch((err) => {
      // Ignored if reader cancelled due to size limit; re-checked below.
      return err;
    });

  const reader = ds.readable.getReader();
  const chunks = [];
  let total = 0;
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      total += value.byteLength;
      if (total > maxBytes) {
        await reader.cancel();
        throw new Error(`decompressed entry exceeds limit (${maxBytes} bytes)`);
      }
      chunks.push(value);
    }
  } finally {
    reader.releaseLock();
  }
  const writeErr = await writePromise;
  if (writeErr instanceof Error) {
    throw writeErr;
  }

  const out = new Uint8Array(total);
  let offset = 0;
  for (const chunk of chunks) {
    out.set(chunk, offset);
    offset += chunk.byteLength;
  }
  return out;
}

/**
 * Parse a PKZIP central directory and extract requested root entries.
 * Supports method 0 (stored) and method 8 (deflate-raw via DecompressionStream).
 *
 * @param {Uint8Array} buf
 * @param {Record<string, number>} targets map of archive-root filename -> max uncompressed bytes
 * @returns {Promise<Record<string, Uint8Array>>}
 */
export async function parseZipEntries(buf, targets) {
  if (!isZipMagic(buf)) {
    throw new Error("invalid ZIP archive: missing PK\\x03\\x04 magic");
  }
  if (buf.byteLength < 22) {
    throw new Error("invalid ZIP archive: truncated");
  }

  const view = new DataView(buf.buffer, buf.byteOffset, buf.byteLength);

  // Locate End of Central Directory (EOCD) record: 0x06054b50
  const minEocdPos = Math.max(0, buf.byteLength - 22 - 65535);
  let eocdPos = -1;
  for (let pos = buf.byteLength - 22; pos >= minEocdPos; pos--) {
    if (view.getUint32(pos, true) === 0x06054b50) {
      const commentLen = view.getUint16(pos + 20, true);
      if (pos + 22 + commentLen === buf.byteLength) {
        eocdPos = pos;
        break;
      }
    }
  }
  if (eocdPos < 0) {
    throw new Error("invalid ZIP archive: End of Central Directory not found");
  }

  const entryCount = view.getUint16(eocdPos + 10, true);
  const cdSize = view.getUint32(eocdPos + 12, true);
  const cdOffset = view.getUint32(eocdPos + 16, true);
  if (cdOffset + cdSize > buf.byteLength) {
    throw new Error("invalid ZIP archive: central directory out of bounds");
  }

  const wanted = new Map(Object.entries(targets));
  const results = {};
  let pos = cdOffset;
  const cdEnd = cdOffset + cdSize;

  for (let i = 0; i < entryCount && pos < cdEnd; i++) {
    if (pos + 46 > cdEnd || view.getUint32(pos, true) !== 0x02014b50) {
      throw new Error("invalid ZIP archive: corrupt central directory header");
    }
    const method = view.getUint16(pos + 10, true);
    const compressedSize = view.getUint32(pos + 20, true);
    const uncompressedSize = view.getUint32(pos + 24, true);
    const nameLen = view.getUint16(pos + 28, true);
    const extraLen = view.getUint16(pos + 30, true);
    const commentLen = view.getUint16(pos + 32, true);
    const localHeaderOffset = view.getUint32(pos + 42, true);

    if (pos + 46 + nameLen + extraLen + commentLen > cdEnd) {
      throw new Error("invalid ZIP archive: central directory entry out of bounds");
    }

    const rawName = textDecoder.decode(
      buf.subarray(pos + 46, pos + 46 + nameLen)
    );
    pos += 46 + nameLen + extraLen + commentLen;

    // Normalize leading "./" and reject path traversal
    const normalized = rawName.replace(/^\.\//, "");
    if (!normalized || normalized.includes("..") || normalized.startsWith("/")) {
      continue;
    }

    // Match root entry (or single-folder wrapped entry if root wasn't found yet)
    const parts = normalized.split("/");
    let matchKey = null;
    if (parts.length === 1 && wanted.has(parts[0])) {
      matchKey = parts[0];
    } else if (parts.length === 2 && wanted.has(parts[1]) && !(parts[1] in results)) {
      matchKey = parts[1];
    }
    if (!matchKey) continue;

    const maxBytes = wanted.get(matchKey);
    if (uncompressedSize > maxBytes) {
      throw new Error(`${matchKey} exceeds size limit (${uncompressedSize} > ${maxBytes})`);
    }
    if (localHeaderOffset + 30 > buf.byteLength) {
      throw new Error(`invalid ZIP archive: local header for ${matchKey} out of bounds`);
    }
    if (view.getUint32(localHeaderOffset, true) !== 0x04034b50) {
      throw new Error(`invalid ZIP archive: bad local header magic for ${matchKey}`);
    }

    const lfNameLen = view.getUint16(localHeaderOffset + 26, true);
    const lfExtraLen = view.getUint16(localHeaderOffset + 28, true);
    const dataStart = localHeaderOffset + 30 + lfNameLen + lfExtraLen;
    const dataEnd = dataStart + compressedSize;
    if (dataEnd > buf.byteLength) {
      throw new Error(`invalid ZIP archive: payload for ${matchKey} out of bounds`);
    }

    const slice = buf.subarray(dataStart, dataEnd);
    if (method === 0) {
      if (slice.byteLength > maxBytes) {
        throw new Error(`${matchKey} exceeds size limit`);
      }
      results[matchKey] = slice.slice();
    } else if (method === 8) {
      results[matchKey] = await inflateRaw(slice, maxBytes);
    } else {
      throw new Error(`unsupported ZIP compression method ${method} for ${matchKey}`);
    }
  }

  return results;
}

function escapeCell(value) {
  return String(value ?? "—")
    .replace(/\|/g, "\\|")
    .replace(/\r?\n/g, " ")
    .trim();
}

export function formatMapShortName(rawMap) {
  if (!rawMap) return "";
  return String(rawMap)
    .replace(/^MAP_HEADER_/, "")
    .split("_")
    .filter(Boolean)
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1).toLowerCase())
    .join(" ");
}

function extractLocationInfo(mark) {
  const game = (mark && mark.game) || {};
  const state = game.state || {};
  const save = game.save || {};
  const version = (mark && mark.version) || {};
  const display = (mark && mark.display) || {};

  const rawMap = state.map || save.map || "";
  const app = game.app || "unknown";
  const appDetail = game.app_detail || "";
  const player = state.player || null;

  let coords = "—";
  if (player && player.x !== undefined && player.z !== undefined) {
    coords = `(${player.x}, ${player.z})` + (player.dir ? ` facing ${player.dir}` : "");
  } else if (save.present && save.x !== undefined && save.z !== undefined) {
    coords = `(${save.x}, ${save.z})` + (save.dir ? ` facing ${save.dir}` : "");
  }

  let screenApp = app;
  if (appDetail && appDetail !== app) {
    screenApp = `${app} (${appDetail})`;
  }

  let saveExactness = "no save";
  if (save.present) {
    if (save.exact) {
      saveExactness = "exact";
    } else {
      const earlier = Number(save.frames_earlier || 0);
      saveExactness = `${earlier} frames earlier`;
    }
  }

  const partyList = Array.isArray(state.party) ? state.party : [];
  const party =
    partyList.length > 0
      ? partyList
          .map((m) => `${m.species} Lv${m.level} ${m.hp}/${m.max_hp}`)
          .join(", ")
      : "—";

  const projectGit = version.project_git || "unknown";
  const libntrGit = version.libntr_git || "unknown";
  const buildSha = `game \`${projectGit}\` / sim \`${libntrGit}\``;

  const platform = version.platform || "unknown";
  const renderer = display.renderer || "unknown";
  const layout = display.layout ? ` (${display.layout})` : "";
  const platformRenderer = `${platform} / ${renderer}${layout}`;

  const mapLabel = rawMap
    ? formatMapShortName(rawMap)
    : appDetail || app || "unknown";

  return {
    rawMap: rawMap || "unknown",
    mapLabel,
    coords,
    screenApp,
    saveExactness,
    party,
    buildSha,
    platformRenderer,
  };
}

export function buildIssueTitle(note, mark) {
  const info = extractLocationInfo(mark);
  const firstLine = (note || "")
    .split(/\r?\n/)
    .map((s) => s.trim())
    .find(Boolean);

  let summary = firstLine || `Bug report in ${info.mapLabel}`;
  if (summary.length > 68) {
    summary = summary.slice(0, 65).trimEnd() + "...";
  }
  return `[Playtest] ${summary} (${info.mapLabel})`;
}

export function buildIssueBody({
  author,
  note,
  mark,
  zipAssetName,
  zipAssetUrl,
  pictureAssetUrl,
  issueNumber = null,
}) {
  const info = extractLocationInfo(mark);
  const lines = [];

  if (author) {
    lines.push(`**Reporter:** ${author}`);
  }
  if (note) {
    lines.push("");
    lines.push(note);
  } else {
    lines.push("");
    lines.push("_No description provided._");
  }

  if (pictureAssetUrl) {
    lines.push("");
    lines.push(`![Screenshot](${pictureAssetUrl})`);
  }

  lines.push("");
  lines.push("### Mark Metadata");
  lines.push("");
  lines.push("| Field | Value |");
  lines.push("|---|---|");
  lines.push(`| **Map** | \`${escapeCell(info.rawMap)}\` |`);
  lines.push(`| **Coords / Facing** | ${escapeCell(info.coords)} |`);
  lines.push(`| **Screen / App** | ${escapeCell(info.screenApp)} |`);
  lines.push(`| **Save Exactness** | ${escapeCell(info.saveExactness)} |`);
  lines.push(`| **Party** | ${escapeCell(info.party)} |`);
  lines.push(`| **Build Git SHA** | ${info.buildSha.replace(/\|/g, "\\|")} |`);
  lines.push(`| **Platform / Renderer** | ${escapeCell(info.platformRenderer)} |`);

  lines.push("");
  lines.push("### Reproduce Locally");
  lines.push("");
  const numToken = issueNumber != null ? String(issueNumber) : "<issue-number>";
  lines.push("```bash");
  lines.push(`python3 tools/dazzling/mark.py open --issue ${numToken} --replay`);
  lines.push("```");

  lines.push("");
  lines.push(`<!-- rage-shake-asset: ${zipAssetName} -->`);
  if (zipAssetUrl) {
    lines.push(`**Mark Archive:** [${zipAssetName}](${zipAssetUrl})`);
  } else {
    lines.push(`**Mark Archive:** \`${zipAssetName}\``);
  }

  return lines.join("\n");
}

function githubHeaders(token, extra = {}) {
  return {
    Authorization: `Bearer ${token}`,
    Accept: "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
    "User-Agent": USER_AGENT,
    ...extra,
  };
}

async function ensureRelease(repo, tag, token) {
  const getUrl = `https://api.github.com/repos/${repo}/releases/tags/${encodeURIComponent(tag)}`;
  const res = await fetch(getUrl, { headers: githubHeaders(token) });
  if (res.ok) {
    return await res.json();
  }
  if (res.status !== 404) {
    const detail = await res.text();
    throw new Error(`GitHub release lookup failed (${res.status}): ${detail.slice(0, 300)}`);
  }

  const createRes = await fetch(`https://api.github.com/repos/${repo}/releases`, {
    method: "POST",
    headers: githubHeaders(token, { "Content-Type": "application/json" }),
    body: JSON.stringify({
      tag_name: tag,
      name: "Playtest Marks",
      body: "Automated storage for Dazzling Platinum Rage Shake playtest bug report archives.",
      draft: false,
      prerelease: true,
    }),
  });
  if (createRes.ok) {
    return await createRes.json();
  }
  // Handle concurrent creation race (422 already_exists)
  if (createRes.status === 422) {
    const retry = await fetch(getUrl, { headers: githubHeaders(token) });
    if (retry.ok) {
      return await retry.json();
    }
  }
  const detail = await createRes.text();
  throw new Error(`GitHub release create failed (${createRes.status}): ${detail.slice(0, 300)}`);
}

async function uploadReleaseAsset(release, assetName, contentType, bytes, token) {
  const baseUploadUrl = String(release.upload_url || "").replace(/\{[^}]*\}$/, "");
  if (!baseUploadUrl) {
    throw new Error("GitHub release response missing upload_url");
  }
  const url = `${baseUploadUrl}?name=${encodeURIComponent(assetName)}`;
  const res = await fetch(url, {
    method: "POST",
    headers: githubHeaders(token, {
      "Content-Type": contentType,
      "Content-Length": String(bytes.byteLength),
    }),
    body: bytes,
  });
  if (!res.ok) {
    const detail = await res.text();
    throw new Error(`GitHub asset upload failed for ${assetName} (${res.status}): ${detail.slice(0, 300)}`);
  }
  return await res.json();
}

async function ensureLabelBestEffort(repo, token) {
  try {
    await fetch(`https://api.github.com/repos/${repo}/labels`, {
      method: "POST",
      headers: githubHeaders(token, { "Content-Type": "application/json" }),
      body: JSON.stringify({
        name: ISSUE_LABEL,
        color: "d93f0b",
        description: "Bug report filed from in-game Rage Shake",
      }),
    });
  } catch {
    // Best-effort only; issue creation will handle fallback if needed.
  }
}

async function createIssue(repo, title, body, token) {
  const issuesUrl = `https://api.github.com/repos/${repo}/issues`;
  await ensureLabelBestEffort(repo, token);

  let res = await fetch(issuesUrl, {
    method: "POST",
    headers: githubHeaders(token, { "Content-Type": "application/json" }),
    body: JSON.stringify({ title, body, labels: [ISSUE_LABEL] }),
  });

  // Fallback without labels if label permissions or validation failed
  if (!res.ok && (res.status === 422 || res.status === 403)) {
    res = await fetch(issuesUrl, {
      method: "POST",
      headers: githubHeaders(token, { "Content-Type": "application/json" }),
      body: JSON.stringify({ title, body }),
    });
  }

  if (!res.ok) {
    const detail = await res.text();
    throw new Error(`GitHub issue create failed (${res.status}): ${detail.slice(0, 300)}`);
  }
  return await res.json();
}

async function patchIssueBody(repo, issueNumber, body, token) {
  try {
    await fetch(`https://api.github.com/repos/${repo}/issues/${issueNumber}`, {
      method: "PATCH",
      headers: githubHeaders(token, { "Content-Type": "application/json" }),
      body: JSON.stringify({ body }),
    });
  } catch {
    // Non-fatal: the issue was already created.
  }
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);

    if (request.method === "GET" && url.pathname === "/health") {
      return jsonResponse({ ok: true }, 200);
    }

    if (request.method !== "POST" || (url.pathname !== "/report" && url.pathname !== "/")) {
      return jsonResponse({ ok: false, error: "not found" }, 404);
    }

    const expectedToken = env && env.PLAYTEST_TOKEN;
    const githubToken = env && env.GITHUB_TOKEN;
    const repo = (env && env.GITHUB_REPO) || DEFAULT_GITHUB_REPO;
    const releaseTag = (env && env.RELEASE_TAG) || DEFAULT_RELEASE_TAG;

    if (!expectedToken || !githubToken) {
      return jsonResponse(
        { ok: false, error: "worker misconfigured: missing required secrets" },
        500
      );
    }

    const providedToken = request.headers.get("X-Playtest-Token") || "";
    const authorized = await constantTimeEqual(providedToken, expectedToken);
    if (!authorized) {
      return jsonResponse({ ok: false, error: "unauthorized" }, 401);
    }

    const contentLengthHeader = request.headers.get("Content-Length");
    if (contentLengthHeader) {
      const declared = Number(contentLengthHeader);
      if (Number.isFinite(declared) && declared > MAX_BODY_BYTES) {
        return jsonResponse(
          { ok: false, error: `payload too large (max ${MAX_BODY_BYTES} bytes)` },
          413
        );
      }
    }

    let bodyBuf;
    try {
      bodyBuf = new Uint8Array(await request.arrayBuffer());
    } catch {
      return jsonResponse({ ok: false, error: "failed to read request body" }, 400);
    }

    if (bodyBuf.byteLength === 0) {
      return jsonResponse({ ok: false, error: "empty request body" }, 400);
    }
    if (bodyBuf.byteLength > MAX_BODY_BYTES) {
      return jsonResponse(
        { ok: false, error: `payload too large (max ${MAX_BODY_BYTES} bytes)` },
        413
      );
    }
    if (!isZipMagic(bodyBuf)) {
      return jsonResponse(
        { ok: false, error: "request body is not a valid ZIP archive" },
        400
      );
    }

    let extracted;
    try {
      extracted = await parseZipEntries(bodyBuf, {
        "mark.json": MAX_MARK_JSON_BYTES,
        "note.txt": MAX_NOTE_TXT_BYTES,
        "picture.png": MAX_PICTURE_PNG_BYTES,
      });
    } catch (err) {
      return jsonResponse(
        { ok: false, error: `invalid ZIP archive: ${err.message}` },
        400
      );
    }

    let mark = null;
    if (extracted["mark.json"]) {
      try {
        mark = JSON.parse(textDecoder.decode(extracted["mark.json"]));
      } catch {
        mark = null;
      }
    }

    const author = decodeHeaderValue(request.headers.get("X-Report-Author"));
    const headerNote = decodeHeaderValue(request.headers.get("X-Report-Note"));
    const fileNote = extracted["note.txt"]
      ? textDecoder.decode(extracted["note.txt"]).trim()
      : "";
    let note = headerNote || fileNote;
    if (headerNote && fileNote && headerNote !== fileNote) {
      note = `${headerNote}\n\n${fileNote}`;
    }

    const stamp = sanitizeStamp(request.headers.get("X-Mark-Folder"));
    const suffix = randomHex(4);
    const zipAssetName = `mark-${stamp}-${suffix}.zip`;
    const picAssetName = `picture-${stamp}-${suffix}.png`;

    try {
      const release = await ensureRelease(repo, releaseTag, githubToken);
      const zipAsset = await uploadReleaseAsset(
        release,
        zipAssetName,
        "application/zip",
        bodyBuf,
        githubToken
      );

      let pictureAssetUrl = "";
      if (isPngMagic(extracted["picture.png"])) {
        try {
          const picAsset = await uploadReleaseAsset(
            release,
            picAssetName,
            "image/png",
            extracted["picture.png"],
            githubToken
          );
          pictureAssetUrl = picAsset.browser_download_url || "";
        } catch {
          // Non-fatal: screenshot is still inside the uploaded zip.
          pictureAssetUrl = "";
        }
      }

      const title = buildIssueTitle(note, mark);
      const draftBody = buildIssueBody({
        author,
        note,
        mark,
        zipAssetName,
        zipAssetUrl: zipAsset.browser_download_url || "",
        pictureAssetUrl,
        issueNumber: null,
      });

      const issue = await createIssue(repo, title, draftBody, githubToken);

      // Patch the issue body so the copy-paste replay command carries the exact #N.
      const finalBody = buildIssueBody({
        author,
        note,
        mark,
        zipAssetName,
        zipAssetUrl: zipAsset.browser_download_url || "",
        pictureAssetUrl,
        issueNumber: issue.number,
      });
      await patchIssueBody(repo, issue.number, finalBody, githubToken);

      return jsonResponse(
        {
          ok: true,
          issue_number: issue.number,
          issue_url: issue.html_url,
          asset: zipAssetName,
        },
        201
      );
    } catch (err) {
      return jsonResponse(
        { ok: false, error: err.message || "relay error" },
        502
      );
    }
  },
};

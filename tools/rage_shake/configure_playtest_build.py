#!/usr/bin/env python3
"""Stamp Rage Shake bug-reporter config into a built macOS/iOS app or IPA.

Writes DZBugReportURL and DZBugReportToken (and optional DZBugReportAuthor)
directly into the built bundle's Info.plist so playtest builds can be handed
to friends without ever checking secrets into git.

Examples:
    # macOS .app (auto ad-hoc re-signs on macOS):
    python3 tools/rage_shake/configure_playtest_build.py \\
        "build_macos_release/Dazzling Platinum.app" \\
        --url "https://my-worker.workers.dev/report" \\
        --token "$PLAYTEST_TOKEN"

    # iOS .app (flat bundle: Dazzling Platinum.app/Info.plist):
    python3 tools/rage_shake/configure_playtest_build.py \\
        "build_ios/Dazzling Platinum.app" \\
        --url "https://my-worker.workers.dev/report" \\
        --token-file ~/.config/dz-playtest-token

    # iOS unsigned .ipa for Sideloadly (updates Payload/*.app/Info.plist):
    python3 tools/rage_shake/configure_playtest_build.py \\
        "build_ios/DazzlingPlatinum.ipa" \\
        --url "https://my-worker.workers.dev/report" \\
        --token "$PLAYTEST_TOKEN"

    # Inspect or strip stamped keys:
    python3 tools/rage_shake/configure_playtest_build.py "build_macos/Dazzling Platinum.app" --show
    python3 tools/rage_shake/configure_playtest_build.py "build_macos/Dazzling Platinum.app" --clear
"""

import argparse
import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
import zipfile

KEY_URL = "DZBugReportURL"
KEY_TOKEN = "DZBugReportToken"
KEY_AUTHOR = "DZBugReportAuthor"
ALL_KEYS = (KEY_URL, KEY_TOKEN, KEY_AUTHOR)


class StamperError(RuntimeError):
    pass


def _mask_secret(value):
    if not value:
        return "<unset>"
    s = str(value)
    if len(s) <= 8:
        return f"<set, {len(s)} chars>"
    return f"{s[:3]}...{s[-3:]} ({len(s)} chars)"


def _detect_plist_format(raw_bytes):
    if raw_bytes.startswith(b"bplist"):
        return plistlib.FMT_BINARY
    return plistlib.FMT_XML


def detect_target(path):
    """Return (kind, plist_or_ipa_path, app_root_or_none).

    kind is one of: 'macos_app', 'ios_app', 'ipa', 'plist'.
    """
    abs_path = os.path.abspath(os.path.expanduser(path))
    if not os.path.exists(abs_path):
        raise StamperError(f"target not found: {abs_path}")

    if os.path.isfile(abs_path):
        lower = abs_path.lower()
        if lower.endswith(".ipa"):
            return "ipa", abs_path, None
        if lower.endswith(".plist"):
            return "plist", abs_path, None
        raise StamperError(
            f"unsupported file target {abs_path!r} (expected .app bundle, .ipa archive, or Info.plist)"
        )

    macos_plist = os.path.join(abs_path, "Contents", "Info.plist")
    if os.path.isfile(macos_plist):
        return "macos_app", macos_plist, abs_path

    ios_plist = os.path.join(abs_path, "Info.plist")
    if os.path.isfile(ios_plist):
        return "ios_app", ios_plist, abs_path

    raise StamperError(
        f"no Info.plist found inside {abs_path} "
        "(checked Contents/Info.plist for macOS and Info.plist for iOS)"
    )


def _apply_plist_changes(data, *, url=None, token=None, author=None, clear=False):
    updated = dict(data)
    if clear:
        for key in ALL_KEYS:
            updated.pop(key, None)
        return updated
    if url is not None:
        url = url.strip()
        if not (url.startswith("https://") or url.startswith("http://")):
            raise StamperError(f"--url must start with https:// or http:// (got {url!r})")
        updated[KEY_URL] = url
    if token is not None:
        token = token.strip()
        if not token:
            raise StamperError("--token cannot be empty")
        updated[KEY_TOKEN] = token
    if author is not None:
        author = author.strip()
        if author:
            updated[KEY_AUTHOR] = author
        else:
            updated.pop(KEY_AUTHOR, None)
    return updated


def _read_plist_file(plist_path):
    try:
        with open(plist_path, "rb") as f:
            raw = f.read()
        fmt = _detect_plist_format(raw)
        return plistlib.loads(raw), fmt
    except Exception as exc:
        raise StamperError(f"failed to parse plist {plist_path}: {exc}") from exc


def _write_plist_file_atomic(plist_path, data, fmt):
    parent = os.path.dirname(os.path.abspath(plist_path))
    fd, tmp_path = tempfile.mkstemp(prefix=".Info.plist.", dir=parent)
    try:
        with os.fdopen(fd, "wb") as f:
            plistlib.dump(data, f, fmt=fmt, sort_keys=False)
        try:
            mode = os.stat(plist_path).st_mode & 0o777
            os.chmod(tmp_path, mode)
        except OSError:
            pass
        os.replace(tmp_path, plist_path)
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


def _find_ipa_plist_entry(zf):
    candidates = [
        info for info in zf.infolist()
        if info.filename.startswith("Payload/")
        and info.filename.endswith(".app/Info.plist")
        and info.filename.count("/") == 2
    ]
    if len(candidates) == 1:
        return candidates[0].filename
    if not candidates:
        raise StamperError("IPA does not contain Payload/*.app/Info.plist")
    names = ", ".join(c.filename for c in candidates)
    raise StamperError(f"IPA contains multiple app Info.plist entries: {names}")


def read_target_config(target_path):
    """Read the stamped DZBugReport* keys from a .app, .ipa, or Info.plist."""
    kind, resolved, _ = detect_target(target_path)
    if kind == "ipa":
        try:
            with zipfile.ZipFile(resolved, "r") as zf:
                entry = _find_ipa_plist_entry(zf)
                data = plistlib.loads(zf.read(entry))
        except StamperError:
            raise
        except Exception as exc:
            raise StamperError(f"failed to inspect IPA {resolved}: {exc}") from exc
    else:
        data, _ = _read_plist_file(resolved)
    return kind, {k: data.get(k) for k in ALL_KEYS}


def _codesign_adhoc(app_path):
    codesign = shutil.which("codesign")
    if not codesign:
        raise StamperError("`codesign` is not installed on this machine; re-run with --no-sign")
    proc = subprocess.run(
        [codesign, "--force", "--deep", "--sign", "-", app_path],
        text=True, capture_output=True, timeout=120,
    )
    if proc.returncode != 0:
        detail = proc.stderr.strip() or proc.stdout.strip()
        raise StamperError(f"codesign failed for {app_path}: {detail}")


def stamp_target(
    target_path,
    *,
    url=None,
    token=None,
    author=None,
    clear=False,
    sign=None,
    output_ipa=None,
):
    """Stamp (or clear) Rage Shake keys in target_path. Returns summary dict."""
    kind, resolved, app_root = detect_target(target_path)

    if output_ipa and kind != "ipa":
        raise StamperError("--output is only supported when the target is an .ipa archive")

    if not clear and url is None and token is None and author is None:
        raise StamperError("nothing to change: pass --url / --token (or --clear / --show)")

    if kind == "ipa":
        if sign is True:
            raise StamperError("cannot ad-hoc codesign an .ipa (Sideloadly signs on install)")
        dst_ipa = os.path.abspath(os.path.expanduser(output_ipa)) if output_ipa else resolved
        dst_dir = os.path.dirname(dst_ipa) or "."
        os.makedirs(dst_dir, exist_ok=True)
        fd, tmp_ipa = tempfile.mkstemp(prefix=".dz-stamped-", suffix=".ipa", dir=dst_dir)
        os.close(fd)
        try:
            with zipfile.ZipFile(resolved, "r") as src_zf:
                plist_entry = _find_ipa_plist_entry(src_zf)
                raw = src_zf.read(plist_entry)
                fmt = _detect_plist_format(raw)
                updated = _apply_plist_changes(
                    plistlib.loads(raw), url=url, token=token, author=author, clear=clear
                )
                new_plist_bytes = plistlib.dumps(updated, fmt=fmt, sort_keys=False)

                with zipfile.ZipFile(tmp_ipa, "w") as dst_zf:
                    for info in src_zf.infolist():
                        if info.filename == plist_entry:
                            new_info = zipfile.ZipInfo(info.filename, date_time=info.date_time)
                            new_info.compress_type = info.compress_type
                            new_info.external_attr = info.external_attr
                            dst_zf.writestr(new_info, new_plist_bytes)
                        else:
                            dst_zf.writestr(info, src_zf.read(info.filename))
            os.replace(tmp_ipa, dst_ipa)
        except Exception:
            try:
                os.unlink(tmp_ipa)
            except OSError:
                pass
            raise
        return {
            "kind": kind,
            "path": dst_ipa,
            "plist": plist_entry,
            "signed": False,
            "values": {k: updated.get(k) for k in ALL_KEYS},
        }

    # macos_app, ios_app, or raw Info.plist
    data, fmt = _read_plist_file(resolved)
    updated = _apply_plist_changes(data, url=url, token=token, author=author, clear=clear)
    _write_plist_file_atomic(resolved, updated, fmt)

    signed = False
    should_sign = sign
    if should_sign is None:
        should_sign = (kind == "macos_app" and sys.platform == "darwin" and shutil.which("codesign") is not None)
    if should_sign:
        if not app_root:
            raise StamperError("--sign requires an .app bundle target")
        _codesign_adhoc(app_root)
        signed = True

    return {
        "kind": kind,
        "path": app_root or resolved,
        "plist": resolved,
        "signed": signed,
        "values": {k: updated.get(k) for k in ALL_KEYS},
    }


def _resolve_token(args):
    if args.token is not None and args.token_file is not None:
        raise StamperError("pass either --token or --token-file, not both")
    if args.token_file is not None:
        path = os.path.abspath(os.path.expanduser(args.token_file))
        try:
            with open(path, encoding="utf-8") as f:
                return f.read().strip()
        except OSError as exc:
            raise StamperError(f"failed to read --token-file {path}: {exc}") from exc
    if args.token is not None:
        return args.token
    env_tok = os.environ.get("DZ_BUG_REPORT_TOKEN")
    return env_tok if env_tok else None


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Stamp Rage Shake bug-reporter config into a macOS/iOS .app or .ipa."
    )
    parser.add_argument("target", help="path to Dazzling Platinum.app, DazzlingPlatinum.ipa, or Info.plist")
    parser.add_argument("--url", help="Cloudflare Worker /report endpoint (or set DZ_BUG_REPORT_URL)")
    parser.add_argument("--token", help="shared X-Playtest-Token secret (or set DZ_BUG_REPORT_TOKEN)")
    parser.add_argument("--token-file", help="read shared secret from a local file instead of argv")
    parser.add_argument("--author", help="optional default reporter name (DZBugReportAuthor)")
    parser.add_argument("--clear", action="store_true", help="remove all DZBugReport* keys from Info.plist")
    parser.add_argument("--show", action="store_true", help="print currently stamped DZBugReport* keys and exit")
    parser.add_argument("--reveal", action="store_true", help="with --show, print the unmasked token")
    sign_group = parser.add_mutually_exclusive_group()
    sign_group.add_argument("--sign", dest="sign", action="store_true", default=None,
                            help="re-sign .app bundle ad-hoc with `codesign --force --deep --sign -`")
    sign_group.add_argument("--no-sign", dest="sign", action="store_false",
                            help="skip ad-hoc re-signing after editing Info.plist")
    parser.add_argument("--output", help="for .ipa targets, write stamped archive to a new path")
    args = parser.parse_args(argv)

    try:
        if args.show:
            kind, values = read_target_config(args.target)
            print(f"Target: {os.path.abspath(args.target)} ({kind})")
            print(f"  {KEY_URL}:    {values.get(KEY_URL) or '<unset>'}")
            tok = values.get(KEY_TOKEN)
            tok_display = tok if args.reveal and tok else _mask_secret(tok)
            print(f"  {KEY_TOKEN}:  {tok_display}")
            if values.get(KEY_AUTHOR):
                print(f"  {KEY_AUTHOR}: {values[KEY_AUTHOR]}")
            return 0

        url = args.url if args.url is not None else os.environ.get("DZ_BUG_REPORT_URL")
        token = _resolve_token(args)
        if not args.clear and (not url or not token) and args.author is None:
            raise StamperError(
                "pass both --url and --token (or --token-file / env vars), or use --clear / --show"
            )

        res = stamp_target(
            args.target,
            url=None if args.clear else url,
            token=None if args.clear else token,
            author=None if args.clear else args.author,
            clear=args.clear,
            sign=args.sign,
            output_ipa=args.output,
        )
        action = "Cleared" if args.clear else "Stamped"
        print(f"{action} {res['path']} ({res['kind']})")
        print(f"  plist:          {res['plist']}")
        print(f"  {KEY_URL}:    {res['values'].get(KEY_URL) or '<unset>'}")
        print(f"  {KEY_TOKEN}:  {_mask_secret(res['values'].get(KEY_TOKEN))}")
        if res["values"].get(KEY_AUTHOR):
            print(f"  {KEY_AUTHOR}: {res['values'][KEY_AUTHOR]}")
        if res["signed"]:
            print("  codesign:       ad-hoc re-signed (`codesign --force --deep --sign -`)")
        return 0
    except StamperError as exc:
        print(f"configure_playtest_build.py: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

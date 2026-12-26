# Rage Shake Cloudflare Worker Relay

Zero-dependency Cloudflare Worker that receives ZIP bug-report archives from the macOS and iOS apps (`POST /report`), stores them on the `playtest-marks` GitHub Release, and opens a formatted GitHub Issue on `Sbr2251/dazzlingPlatinum` with a one-liner to replay the exact moment locally.

## Deploy (5 Steps)

Prerequisites: Node.js + [Wrangler](https://developers.cloudflare.com/workers/wrangler/) (`npm install -g wrangler` or `npx wrangler`).

1. **Authenticate Wrangler:**
   ```bash
   cd tools/rage_shake/worker
   wrangler login
   ```

2. **Set `GITHUB_TOKEN`** (create a fine-grained Personal Access Token scoped **only** to `Sbr2251/dazzlingPlatinum` with **Contents: Read and write** and **Issues: Read and write**):
   ```bash
   wrangler secret put GITHUB_TOKEN
   ```

3. **Set `PLAYTEST_TOKEN`** (generate a random shared secret, e.g. `openssl rand -hex 24`):
   ```bash
   wrangler secret put PLAYTEST_TOKEN
   ```

4. **Deploy the Worker:**
   ```bash
   wrangler deploy
   ```
   Verify it is live:
   ```bash
   curl https://<your-worker>.workers.dev/health
   # {"ok":true}
   ```

5. **Stamp your playtest `.app` or `.ipa`** (never commit tokens to git):
   ```bash
   # macOS app (also re-signs ad-hoc):
   python3 tools/rage_shake/configure_playtest_build.py \
     "build_macos_release/Dazzling Platinum.app" \
     --url "https://<your-worker>.workers.dev/report" \
     --token "<your-playtest-token>"

   # iOS unsigned IPA for Sideloadly:
   python3 tools/rage_shake/configure_playtest_build.py \
     "build_ios/DazzlingPlatinum.ipa" \
     --url "https://<your-worker>.workers.dev/report" \
     --token "<your-playtest-token>"
   ```

## Reproducing a Filed Issue

Every issue filed by the Worker embeds the asset marker and a ready-to-run command:

```bash
python3 tools/dazzling/mark.py open --issue <N> --replay
```

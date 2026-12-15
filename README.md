# tangjyy.com mirror archive

Timestamped mirrors of [tangjyy.com](https://tangjyy.com)「百字文:解詞」,
kept for researching the site's history. The site owner has verbally
entrusted this archiving to the repository owner.

Every snapshot is published as a **GitHub Release** whose tag carries the
snapshot time (Asia/Taipei). Nothing is overwritten: compare two
releases' `manifest.json` files to see exactly which content files
changed, appeared or disappeared between snapshots.

## Schedule

| Release | When (Asia/Taipei) | Contents |
|---|---|---|
| `weekly-YYYYMMDD-HHMMSS` | every Tuesday ~03:17 | Text mirror: single self-contained HTML + raw `book/` text data + `manifest.json` (SHA-256 per file) |
| `monthly-YYYYMMDD-HHMMSS` | every 15th ~04:17 | The bigger mirror: everything in the weekly snapshot, **plus every image referenced by the mirrored pages**, preserved at its original site path under `images/` with `images-manifest.json` |

Runs are automated by [GitHub Actions](.github/workflows/mirror.yml).
A run can also be started manually from the Actions tab
(*Mirror tangjyy.com* → *Run workflow*), or by pushing a commit whose
message contains `[mirror-weekly]` or `[mirror-monthly]`.

Each release contains:

- `tangjyy-<mode>-<timestamp>.zip` — the complete snapshot folder
- `baiziwen-jieci-<timestamp>.html` — the single-file mirror; download
  and double-click to read the whole site offline, no server needed
- `sha256sums.txt` — checksums for both assets

## Scope and limits

- The mirror covers the「百字文:解詞」site reached from `bigpier.html`:
  its three navigation levels (~1,555 content files) and lecture notes.
  Other sections of the tangjyy.com domain are not included.
- The weekly HTML is **text-only** by design: images and audio are
  stripped (the site's audio is broken on the original site too). The
  monthly release preserves the images separately under `images/`.
- The target site's TLS certificate does not pass verification, so the
  crawler connects with an unverified context and only reads public
  pages.

## Running it yourself

Only Python ≥ 3.8 standard library is needed — no `pip install`.

```bash
python mirror.py            # weekly-style text snapshot into snapshots/
python mirror.py --images   # monthly-style: also download all images
python mirror.py --lite     # keep only the single HTML + notes
python mirror.py --jobs 1   # download one file at a time (default: 6)
```

On Windows, double-click `一鍵鏡像.bat`. The full method, site structure
and every pitfall found are documented in [說明.md](說明.md) (Chinese).

## Rights

The mirroring **code** in this repository is MIT-licensed (see
[LICENSE](LICENSE)). The archived **site content** in the releases
remains the property of its owner and is reproduced here for historical
research with the owner's verbal permission.

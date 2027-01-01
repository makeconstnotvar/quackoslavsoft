# Quackoslav Software site

Static site for `quackoslavsoft.ru` in Russian, English, Spanish, Brazilian Portuguese, French, German, Italian, Turkish, Indonesian, Simplified Chinese, and Japanese. Russian routes omit the language segment. English routes use `en/`, and Brazilian Portuguese and Simplified Chinese use `pt-br/` and `zh-cn/`.

## Edit and verify

Use Python 3.10+ and the libwebp command line tools (`cwebp` and `dwebp`). The project includes the Codex skills `seo-audit`, `ai-seo` and `schema` under `.agents/skills/`, with revisions recorded in `skills-lock.json`. These files stay outside the deployment archive.

1. Edit the source content. The localized comparison table is in `content/games/selection.json`. Verify game rules, screenshots and links to public stores before updating the wording. Add verified Android package IDs to `RUSTORE_PACKAGES` in `scripts/site_config.py`.
2. Record the date of the last substantive update for each affected page in `content/lastmod.json`. Use a date in YYYY-MM-DD format for all languages, or an object such as `{"default":"2026-12-18","pt-BR":"2026-12-23"}` for a translation update. Preserve dates for unchanged pages.
3. After replacing game art, run `python3 scripts/build-previews.py`. Commit the generated 160 px icons and 540 px screenshots under `games/media/preview/` alongside the originals. Review unused preview paths printed by the tool and remove obsolete files.
4. Rebuild and verify from the site root before deploying.

```sh
python3 scripts/build-games.py
python3 scripts/build-site-locales.py
python3 scripts/build-previews.py --check
python3 scripts/build-games.py --check
python3 scripts/build-site-locales.py --check
python3 scripts/check-site.py
```

### Content sources

- Keep the Google Search Console verification file at the root. Both the deployment script and the site checker verify its contents on each release.
- Add a game to `APP_STORE_IDS` in `scripts/site_config.py` only after checking that it is free and publicly available in the App Store. Verify the numeric ID and storefront coverage. The generators use these IDs for game pages, the catalog, the homepage, Safari Smart App Banners and `llms.txt`. The mainland China storefront is excluded. Use the existing provider token and set the campaign token to the game slug with underscores followed by `_home`, `_catalog` or `_game` according to the source page. Keep the same tokens across languages.

- Game and catalog copy lives in `content/games/`. Run `python3 scripts/build-games.py` and `python3 scripts/build-site-locales.py` after editing it. The homepage links use the featured game names and summaries. The catalog generator also updates `sitemap.xml` and `llms.txt`.
- The Russian and English homepages, Quack Shift pages, and game policy pages are the source for `scripts/build-site-locales.py`. The other nine languages use translation files in `content/site/`.
- When the English source changes, extract the new strings with `python3 scripts/build-site-locales.py --extract /tmp/quack-site-en.json`. Compare them with `content/site/source.json`, update the nine translations in the corresponding order, replace the reference JSON, and run the generator.
- Commit the generated HTML, sitemap and `llms.txt` alongside the source edits.
- The 11 site locales are defined in `scripts/site_config.py`. The interface languages in `content/games/interface-languages.json` describe the games separately. When adding a locale, include its directory in `scripts/deploy.sh` and the direct IP allowlist in `deploy/nl-ip.caddy`.
- Each Spider and Durak page has four localized screenshots. The December 18, 2026 set comes from the Godot render captures under `cards/artifacts/app-store/{spider-20261218/screens,durak-marketing-current/durak}` at the 1206 × 2622 iPhone layout. Encode with `cwebp -q 88 -m 5 -sharp_yuv -resize 804 1748 input.png -o output.webp`. Keep the same shot order as `SCREENS` and update the corresponding captions, examples, preview status and store availability when replacing the shots. The original Russian table paths are preserved. Both generators include a content hash in CSS and screenshot URLs. Regenerate pages after changing these assets.
- Forty Thieves uses the 1.3.0 captures from `cards/artifacts/forty-asc-20261231/media/screens/<locale>/iphone/{01-table,03-menu,02-album,05-queen}.png` in that order. All locales show the same deal after 77 moves. Check the preview notice against the public App Store version when updating the page.
- The other five published solitaire games use the table and rules captures from `cards/artifacts/lineup-20261220/screenshots/<game>/<locale>/iphone/{01-table,03-rules}.png`. For these games and Forty Thieves, encode each 1290 × 2796 capture with `cwebp -q 86 -m 5 -sharp_yuv -resize 804 0 input.png -o output.webp`. Match the filenames to `SCREENS` in `scripts/site_config.py`. Verify each localized example move against the visible cards in that locale before regenerating the pages.
- Duck Caravan is an iPhone arcade game with a Russian interface. All site languages use two Russian screenshots from the same run. The island and crocodile captures are 1320 × 2868 PNGs encoded with `cwebp -q 86 -m 5 -sharp_yuv -resize 804 0`. The matching privacy pages link to `games/caravan/licenses.txt`, generated from Godot 4.8’s license and copyright data.
- All content, image links, alternate language links and structured data are static HTML. The sitemap lists the privacy policies for the games and the featured screenshots. The public IndexNow verification key is the 32-character text file at the site root. After verification submit only changed public URLs to [IndexNow](https://www.indexnow.org/documentation). Its response acknowledges receipt. Use the search engines’ webmaster reports to check indexing.

## Deployment

Caddy serves `/var/www/quackoslavsoft.ru/current` over HTTPS on two servers. Both accept `quackoslavsoft.ru` and redirect `www` to the apex.

| Site | IP | Caddy site blocks | Profile API |
| --- | --- | --- | --- |
| Netherlands | `82.25.60.78` | [Domain](deploy/nl.caddy), [IP](deploy/nl-ip.caddy) | Local service on loopback port 18765 |
| Russia | `185.149.146.59` | [Domain](deploy/ru.caddy) | HTTPS proxy to the Netherlands |

Review new public files and add them to Git. Run `./scripts/deploy.sh --dry-run` to check SSH host keys, remote directories, GNU `mv --exchange` support, TLS and the upload manifest. Run `./scripts/deploy.sh` to publish one archive of the working copies of tracked public files to the Netherlands, then Russia. Both servers must pass the initial checks. On macOS, `DEPLOY_INTERFACE=en0` optionally selects a specific network interface for SSH and HTTPS.

Each server swaps directories atomically, saves the previous site in `/var/www/quackoslavsoft.ru/backups/<release>` and verifies representative files against the archive with HTTPS pinned to that server. Verification failure restores that server. The first server can remain on the new release if the second fails. Fix the cause and repeat the same release with `./scripts/deploy.sh root@185.149.146.59`, or exchange `current` with the printed backup on the updated server using `mv -T --exchange`. Check both versions after a network interruption. Run `python3 scripts/check-site.py --published` for a full comparison via public DNS. Repeat with `--resolve 82.25.60.78` and `--resolve 185.149.146.59` to check each server independently. The checker uses curl and supports `--interface en0`. It compares the pages and linked assets byte for byte, checks crawler access on sample routes and requests every WebP with the Googlebot-Image user agent.

### Routing and recovery

The Caddy files above contain only this site's blocks. Other sites share each server. Preserve their blocks, back up the active configuration, validate the complete Caddyfile and reload Caddy after changes. The static deployment script leaves Caddy configuration alone. On the domain, Caddy redirects directory paths and explicit index.html requests to the canonical trailing slash URL and caches images for a day. HTML and discovery files are revalidated on each visit. Keep file_server’s directory redirects intact when changing routing. Both servers use independent domain certificates. Each answers local HTTP-01 challenges and forwards unrecognized challenge tokens to the other server once. Keep port 80 reachable on both. The [direct catalog](https://82.25.60.78/games/) uses a separate IP certificate and serves static pages with `X-Robots-Tag: noindex`.

On 2026-12-16 the NS settings at Timeweb were changed to `ns1.gcorelabs.net` and `ns2.gcdn.services`. Gcore hosts a dynamic A record with TTL 120 seconds. The picker order is Healthcheck → Country → Default → First N (1). The Russian address has country RU. The Dutch address has fallback enabled. Both records are active. Gcore checks each IP every five minutes with HTTPS on port 443, Host `quackoslavsoft.ru`, `GET /games/`, a 10-second timeout and expected status 200. Check **Health check logs** in the record menu. A resolver's location or client subnet can differ from a visitor's actual location. Cached responses can outlive a change in server health.

Keep `www` as a CNAME to the apex. Timeweb handles mail. Preserve both MX records, the SPF TXT record and the TXT record at `dkim._domainkey`. Before any future delegation change, compare the complete zones, check the parent DS record, and verify both servers and the single-address cases on the proposed DNS service. For rollback during migration, first verify the previous Timeweb zone on `ns1.timeweb.ru`, `ns2.timeweb.ru`, `ns3.timeweb.org` and `ns4.timeweb.org`. Keep both zones serving valid responses during cache expiry.

Check the delegation at the parent, then query each Gcore nameserver directly with sample Russian and Dutch network prefixes.

```sh
dig @a.dns.ripn.net quackoslavsoft.ru NS +norecurse +noall +authority
for ns in ns1.gcorelabs.net ns2.gcdn.services; do
  for prefix in 77.88.8.0/24 82.25.60.0/24; do
    dig "@$ns" quackoslavsoft.ru A +norecurse "+subnet=$prefix" +noall +answer
  done
done
```

Monitor `/card-profile/health` separately. Both frontends use the same profile service and database in the Netherlands. Its outage affects profile sync on both paths. The catalog remains available on the Russian server.

```sh
for ip in 82.25.60.78 185.149.146.59; do
  for uri in /games/ /games/durak/ /games/privacy/ /card-profile/health; do
    curl -fsS --resolve "quackoslavsoft.ru:443:$ip" --max-time 12 \
      -o /dev/null -w "$ip $uri %{http_code}\n" "https://quackoslavsoft.ru$uri"
  done
done
```

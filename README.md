# Quackoslav Software site

Static site for `quackoslavsoft.ru` in Russian, English, Spanish, Brazilian Portuguese, French, German, Simplified Chinese, and Japanese. Russian routes omit the language segment. English routes use `en/`, and Brazilian Portuguese and Simplified Chinese use `pt-br/` and `zh-cn/`.

## Edit and verify

- Game and catalog copy lives in `content/games/`. Run `python3 scripts/build-games.py` after editing it. This also updates `sitemap.xml` and `llms.txt`.
- The Russian and English homepages, Quack Shift pages, and game policy pages are the source for `scripts/build-site-locales.py`. The other six languages use translation files in `content/site/`.
- When the English source changes, extract the new strings with `python3 scripts/build-site-locales.py --extract /tmp/quack-site-en.json`. Compare them with `content/site/source.json`, update the six translations in the corresponding order, replace the reference JSON, and run the generator.
- Commit the generated HTML alongside the source edits. Run both generators with `--check`, then run `python3 scripts/check-site.py`.
- Game WebP images under `games/media/` come from app icons and iPhone table captures in the Cards repository. The public IndexNow verification key is the 32-character text file at the site root.

## Deployment

Caddy serves `/var/www/quackoslavsoft.ru/current` over HTTPS on two servers. The public A record still points to Russia as of 2026-12-15. The Netherlands mirror is ready for a DNS cutover.

| Site | IP | Caddy site blocks | Profile API |
| --- | --- | --- | --- |
| Netherlands | `82.25.60.78` | [Domain](deploy/nl.caddy), [IP](deploy/nl-ip.caddy) | Local service on loopback port 18765 |
| Russia | `185.149.146.59` | [Domain](deploy/ru.caddy) | HTTPS proxy to the Netherlands |

Review new public files and add them to Git. Run `./scripts/deploy.sh --dry-run` to check SSH host keys, remote directories, GNU `mv --exchange` support, TLS and the upload manifest. Run `./scripts/deploy.sh` to publish one archive of the working copies of tracked public files to the Netherlands, then Russia. Both servers must pass the initial checks. On macOS, `DEPLOY_INTERFACE=en0` optionally selects a specific network interface for SSH and HTTPS.

Each server swaps directories atomically, saves the previous site in `/var/www/quackoslavsoft.ru/backups/<release>` and verifies representative files against the archive with HTTPS pinned to that server. Verification failure restores that server. The first server can remain on the new release if the second fails. Fix the cause and repeat the same release with `./scripts/deploy.sh root@185.149.146.59`, or exchange `current` with the printed backup on the updated server using `mv -T --exchange`. Check both versions after a network interruption. Run `python3 scripts/check-site.py --published` for a full comparison via public DNS.

### Routing and recovery

The Caddy files above contain only this site's blocks. Other sites share each server. Preserve their blocks, back up the active configuration, validate the complete Caddyfile and reload Caddy after changes. The static deployment script leaves Caddy configuration alone. Both servers use independent domain certificates. Each answers local HTTP-01 challenges and forwards unrecognized challenge tokens to the other server once. Keep port 80 reachable on both. The [direct catalog](https://82.25.60.78/games/) uses a separate IP certificate and serves static pages with `X-Robots-Tag: noindex`.

Before changing delegation, copy and compare the entire existing zone, including mail and verification records. Keep `www` as a CNAME to the apex. The intended apex policy returns one healthy address per query, preferring Russia for RU and the Netherlands elsewhere. Check each IP with the domain as the TLS server name and HTTP Host, requesting `GET /games/` and expecting 200. Verify the provider's answers for both regions and both single-server failure cases before switching NS. Retain the old zone for rollback.

Monitor `/card-profile/health` separately. Both frontends use the same profile service and database in the Netherlands. Its outage affects profile sync on both paths. The catalog remains available on the Russian server.

```sh
for ip in 82.25.60.78 185.149.146.59; do
  for path in /games/ /games/durak/ /games/privacy/ /card-profile/health; do
    curl -fsS --resolve "quackoslavsoft.ru:443:$ip" --max-time 12 \
      -o /dev/null -w "$ip $path %{http_code}\n" "https://quackoslavsoft.ru$path"
  done
done
```

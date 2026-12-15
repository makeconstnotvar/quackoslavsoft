# Quackoslav Software site

Static site for `quackoslavsoft.ru` in Russian, English, Spanish, Brazilian Portuguese, French, German, Simplified Chinese, and Japanese. Russian routes omit the language segment. English routes use `en/`, and Brazilian Portuguese and Simplified Chinese use `pt-br/` and `zh-cn/`.

## Edit and verify

- Game and catalog copy lives in `content/games/`. Run `python3 scripts/build-games.py` after editing it. This also updates `sitemap.xml` and `llms.txt`.
- The Russian and English homepages, Quack Shift pages, and game policy pages are the source for `scripts/build-site-locales.py`. The other six languages use translation files in `content/site/`.
- When the English source changes, extract the new strings with `python3 scripts/build-site-locales.py --extract /tmp/quack-site-en.json`. Compare them with `content/site/source.json`, update the six translations in the corresponding order, replace the reference JSON, and run the generator.
- Commit the generated HTML alongside the source edits. Run both generators with `--check`, then run `python3 scripts/check-site.py`.
- Game WebP images under `games/media/` come from app icons and iPhone table captures in the Cards repository. The public IndexNow verification key is the 32-character text file at the site root.

## Deployment

Caddy serves `/var/www/quackoslavsoft.ru/current` over HTTPS on two servers. Both accept `quackoslavsoft.ru` and redirect `www` to the apex.

| Site | IP | Caddy site blocks | Profile API |
| --- | --- | --- | --- |
| Netherlands | `82.25.60.78` | [Domain](deploy/nl.caddy), [IP](deploy/nl-ip.caddy) | Local service on loopback port 18765 |
| Russia | `185.149.146.59` | [Domain](deploy/ru.caddy) | HTTPS proxy to the Netherlands |

Review new public files and add them to Git. Run `./scripts/deploy.sh --dry-run` to check SSH host keys, remote directories, GNU `mv --exchange` support, TLS and the upload manifest. Run `./scripts/deploy.sh` to publish one archive of the working copies of tracked public files to the Netherlands, then Russia. Both servers must pass the initial checks. On macOS, `DEPLOY_INTERFACE=en0` optionally selects a specific network interface for SSH and HTTPS.

Each server swaps directories atomically, saves the previous site in `/var/www/quackoslavsoft.ru/backups/<release>` and verifies representative files against the archive with HTTPS pinned to that server. Verification failure restores that server. The first server can remain on the new release if the second fails. Fix the cause and repeat the same release with `./scripts/deploy.sh root@185.149.146.59`, or exchange `current` with the printed backup on the updated server using `mv -T --exchange`. Check both versions after a network interruption. Run `python3 scripts/check-site.py --published` for a full comparison via public DNS.

### Routing and recovery

The Caddy files above contain only this site's blocks. Other sites share each server. Preserve their blocks, back up the active configuration, validate the complete Caddyfile and reload Caddy after changes. The static deployment script leaves Caddy configuration alone. Both servers use independent domain certificates. Each answers local HTTP-01 challenges and forwards unrecognized challenge tokens to the other server once. Keep port 80 reachable on both. The [direct catalog](https://82.25.60.78/games/) uses a separate IP certificate and serves static pages with `X-Robots-Tag: noindex`.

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

# Quackoslav Software site

Static site for `quackoslavsoft.ru` in Russian, English, Spanish, Brazilian Portuguese, French, German, Simplified Chinese, and Japanese. Russian routes omit the language segment. English routes use `en/`, and Brazilian Portuguese and Simplified Chinese use `pt-br/` and `zh-cn/`.

## Edit and verify

- Game and catalog copy lives in `content/games/`. Run `python3 scripts/build-games.py` after editing it. This also updates `sitemap.xml` and `llms.txt`.
- The Russian and English homepages, Quack Shift pages, and game policy pages are the source for `scripts/build-site-locales.py`. The other six languages use translation files in `content/site/`.
- When the English source changes, extract the new strings with `python3 scripts/build-site-locales.py --extract /tmp/quack-site-en.json`. Compare them with `content/site/source.json`, update the six translations in the corresponding order, replace the reference JSON, and run the generator.
- Commit the generated HTML alongside the source edits. Run both generators with `--check`, then run `python3 scripts/check-site.py`.
- Game WebP images under `games/media/` come from app icons and iPhone table captures in the Cards repository. The public IndexNow verification key is the 32-character text file at the site root.

## Deployment

Caddy serves the static files from `/var/www/quackoslavsoft.ru/current` on the Quackoslavsoft server. The apex DNS record points to that server.

Run `./scripts/deploy.sh` to publish. It defaults to `root@185.149.146.59` and accepts another `user@host` when needed. It requires a trusted SSH host key, keeps a backup outside the public directory, and verifies representative production pages and indexing files over HTTPS. Use `--dry-run` to check the destination and see the upload manifest. After publishing, `python3 scripts/check-site.py --published` compares every page in the sitemap and its linked files over HTTPS.

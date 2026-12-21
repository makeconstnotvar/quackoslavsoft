#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: ./scripts/deploy.sh [--dry-run] [[user@]IPv4]

Publish one snapshot of the tracked site files to the Netherlands, then Russia.
Pass a single IPv4 target to deploy just that node. Set DEPLOY_INTERFACE=en0
to use a specific macOS interface for SSH and HTTPS. SSH may ask for a password.
EOF
}

dry_run=false
if [[ ${1:-} == --help || ${1:-} == -h ]]; then
  usage
  exit 0
fi
if [[ ${1:-} == --dry-run ]]; then
  dry_run=true
  shift
fi
targets=(root@82.25.60.78 root@185.149.146.59)
if (( $# )); then
  octet='(25[0-5]|2[0-4][0-9]|1[0-9]{2}|[1-9]?[0-9])'
  address="^([a-zA-Z0-9_][a-zA-Z0-9_-]*@)?($octet\.){3}$octet$"
  if (( $# != 1 )) || [[ ! $1 =~ $address ]]; then
    usage >&2
    exit 2
  fi
  targets=("$1")
fi

domain=quackoslavsoft.ru
remote_root=/var/www/$domain
release=$(date -u +%Y%m%dT%H%M%SZ)-$$
backup=$remote_root/backups/$release
repo_root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
cd "$repo_root"

for tool in git ssh tar curl cmp mktemp; do
  command -v "$tool" >/dev/null || { printf 'Missing command: %s\n' "$tool" >&2; exit 1; }
done

tmp_dir=$(mktemp -d /tmp/quackoslav-deploy.XXXXXXXX)
ssh_options=(-o StrictHostKeyChecking=yes -o UpdateHostKeys=no -o ConnectTimeout=10
             -o ControlMaster=auto -o ControlPersist=120 -o "ControlPath=$tmp_dir/%C")
curl_options=(-q -sS --noproxy '*' --retry 2 --max-time 20 -H 'Cache-Control: no-cache')
cleanup() {
  for target in "${targets[@]}"; do
    ssh "${ssh_options[@]}" -O exit "$target" >/dev/null 2>&1 || true
  done
  rm -rf -- "$tmp_dir"
}
trap cleanup EXIT
if [[ -n ${DEPLOY_INTERFACE:-} ]]; then
  [[ $DEPLOY_INTERFACE =~ ^[a-zA-Z0-9_]+$ && -x /usr/bin/nc ]] || { echo 'Invalid macOS interface or missing nc' >&2; exit 2; }
  ssh_options+=(-o "ProxyCommand=/usr/bin/nc -b $DEPLOY_INTERFACE -G 8 %h %p")
  curl_options+=(--interface "$DEPLOY_INTERFACE")
fi

google_verification=googlee4ac2693a48dec5d.html
files=("$google_verification" index.html en es pt-br fr de it tr id zh-cn ja styles.css assets games quack-shift robots.txt sitemap.xml llms.txt)
for key_file in ./*.txt; do
  name=${key_file#./}
  if [[ $name =~ ^[a-f0-9]{32}\.txt$ ]]; then files+=("$name"); fi
done

# Refuse a partial release if a new page or asset still needs to be added to Git.
git ls-files -z --others --exclude-standard -- "${files[@]}" > "$tmp_dir/untracked"
if [[ -s $tmp_dir/untracked ]]; then
  printf 'Untracked files in the public site. Review before publishing:\n' >&2
  tr '\0' '\n' < "$tmp_dir/untracked" >&2
  exit 1
fi

# Package only public, tracked files. Never traverse a symlink in the source tree.
git ls-files -z -- "${files[@]}" > "$tmp_dir/manifest"
if [[ -n $(find "${files[@]}" -type l -print -quit) ]]; then
  echo 'Symlink in static site tree' >&2
  exit 1
fi
while IFS= read -r -d '' path; do
  if [[ ! -f $path || $path == .* || $path == */.* || ! $path =~ \.(html|css|webp|png|xml|txt)$ ]]; then
    printf 'Unexpected or missing public file: %s\n' "$path" >&2
    exit 1
  fi
done < "$tmp_dir/manifest"
COPYFILE_DISABLE=1 tar --no-xattrs -cf "$tmp_dir/site.tar" --null -T "$tmp_dir/manifest"
mkdir "$tmp_dir/site"
tar -xf "$tmp_dir/site.tar" -C "$tmp_dir/site"

# Check both destinations, including the domain certificate, before modifying either.
for target in "${targets[@]}"; do
  printf 'Preflight: %s:%s/current\n' "$target" "$remote_root"
  ssh "${ssh_options[@]}" "$target" "
    set -eu
    cd '$remote_root'
    test -d current
    test ! -L current
    test -w .
    test ! -L backups
    if [ -e backups ]; then test -d backups; test -w backups; fi
    test ! -e '$backup'
    command -v tar >/dev/null
    mv --help | grep -q -- '--exchange'
    if [ \"\$(id -u)\" = 0 ]; then runuser -u caddy -- test -x .; fi"
  curl "${curl_options[@]}" --fail --resolve "$domain:443:${target##*@}" "https://$domain/" -o /dev/null
done

if [[ $dry_run == true ]]; then
  printf 'Files that would be copied:\n'
  tar -tf "$tmp_dir/site.tar"
  printf 'Dry run complete; no files changed.\n'
  exit 0
fi

verify() {
  local ip=$1 file url status
  for file in "$google_verification" index.html en/index.html styles.css ja/index.html it/index.html tr/index.html id/index.html quack-shift/de/support/index.html \
      games/index.html games/durak/index.html games/pt-br/spider/index.html games/tr/solitaire/privacy/index.html games/media/id/durak-defense.webp sitemap.xml llms.txt \
      games/privacy/index.html games/en/privacy/index.html games/privacy/licenses.txt; do
    url="https://$domain/${file%index.html}"
    status=$(curl "${curl_options[@]}" --resolve "$domain:443:$ip" "$url?deploy=$release" \
      -o "$tmp_dir/response" -w '%{http_code}') || return 1
    if [[ $status != 200 ]] || ! cmp -s "$tmp_dir/site/$file" "$tmp_dir/response"; then
      printf 'Verification failed: %s %s (HTTP %s)\n' "$ip" "$url" "$status" >&2
      return 1
    fi
    printf 'Verified: %s %s\n' "$ip" "$url"
  done
}

# Atomically exchange the staged tree and current. The old tree becomes the backup.
swap="mv -T --exchange '$remote_root/current' '$backup'"
for target in "${targets[@]}"; do
  printf 'Deploying to %s. Backup: %s\n' "$target" "$backup"
  ssh "${ssh_options[@]}" "$target" "
    set -eu
    mkdir -p '$remote_root/backups'
    mkdir '$backup'
    cd '$backup'
    tar --no-same-owner -xf -
    chmod -R u=rwX,go=rX .
    test -s index.html
    test -s games/index.html
    if [ \"\$(id -u)\" = 0 ]; then runuser -u caddy -- test -r games/index.html; fi
    $swap" < "$tmp_dir/site.tar"
  if ! verify "${target##*@}"; then
    printf 'Restoring previous site on %s\n' "$target" >&2
    ssh "${ssh_options[@]}" "$target" "$swap"
    exit 1
  fi
done
printf 'Deployment complete. Previous site on each updated host: %s\n' "$backup"

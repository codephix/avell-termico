#!/bin/bash
set -euo pipefail
export PATH=/usr/bin:/bin:/usr/sbin:/sbin LC_ALL=C.UTF-8
export SOURCE_DATE_EPOCH=1798156800
umask 022
cd "$(dirname "$0")"
name=avell-termico
version=$(awk '/^Version:/ {print $2}' packaging/control)
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
root="$tmp/pkg"
pkg="${name}_${version}_all.deb"
mkdir -p dist "$root/usr/lib/$name" "$root/usr/share/doc/$name"
install -Dm644 packaging/control "$root/DEBIAN/control"
install -Dm644 "packaging/$name.service" "$root/usr/lib/systemd/user/$name.service"
install -m644 app/{monitor.py,sensores.py,painel.py,cool.svg,warm.svg,hot.svg} "$root/usr/lib/$name/"
install -Dm755 "packaging/$name" "$root/usr/bin/$name"
install -Dm644 packaging/br.local.Avell.Termico.desktop "$root/usr/share/applications/br.local.Avell.Termico.desktop"
install -Dm644 app/warm.svg "$root/usr/share/icons/hicolor/scalable/apps/$name.svg"
install -m644 README.md "$root/usr/share/doc/$name/"
install -Dm644 docs/painel.png "$root/usr/share/doc/$name/docs/painel.png"
(cd "$root" && find usr -type f -print0 | sort -z | xargs -0 md5sum > DEBIAN/md5sums)
find "$root" -exec touch -h -d "@$SOURCE_DATE_EPOCH" {} +
dpkg-deb --root-owner-group -Zxz --build "$root" "dist/$pkg"
(cd dist && sha256sum "$pkg" > SHA256SUMS && sha256sum --check SHA256SUMS)

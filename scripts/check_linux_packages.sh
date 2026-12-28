#!/usr/bin/env bash
# Install and remove the local packages in disposable containers.
set -euo pipefail
cd "$(dirname "$0")/.."

engine=${CONTAINER_ENGINE:-docker}
expected=$(release/MyDrop --version)
notices=$(sha256sum release/MyDrop-NOTICES.txt | cut -d" " -f1)

check_package() {
  local image=$1 package=$2
  echo "Testing $package on $image"
  "$engine" run --rm -i --network none "$image" sh -ec '
    cd /tmp
    cat > "$1"
    case "$1" in
      *.deb) apt-get install -y "./$1" ;;
      *.rpm) dnf --disablerepo="*" install -y "./$1" ;;
    esac

    test "$(mydrop --version)" = "$2"
    echo "$3  /usr/share/doc/mydrop/MyDrop-NOTICES.txt" | sha256sum -c -
    mydrop start --background --host 127.0.0.1 --port 0 --approve >/dev/null
    mydrop status | grep -q running
    mydrop stop

    case "$1" in
      *.deb) apt-get remove -y mydrop ;;
      *.rpm) dnf --disablerepo="*" remove -y mydrop ;;
    esac
    test ! -e /usr/bin/mydrop
    test ! -e /usr/share/doc/mydrop/MyDrop-NOTICES.txt
  ' sh "$package" "$expected" "$notices" < "release/$package"
}

check_package docker.io/library/ubuntu:24.04 mydrop.deb
check_package docker.io/library/debian:13-slim mydrop.deb
check_package registry.fedoraproject.org/fedora:44 mydrop.rpm

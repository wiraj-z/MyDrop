#!/bin/sh
# Place next to the standalone MyDrop executable, or pass its path as argument.
set -eu
source_file=${1:-"$(dirname "$0")/MyDrop"}
bin_dir=${XDG_BIN_HOME:-"$HOME/.local/bin"}
destination="$bin_dir/mydrop"
if [ ! -f "$source_file" ]; then
    echo "Missing standalone executable: $source_file" >&2
    exit 1
fi
if [ -e "$destination" ] || [ -L "$destination" ]; then
    echo "An installation already exists at $destination. No files changed." >&2
    exit 1
fi
notices="$(dirname "$source_file")/MyDrop-NOTICES.txt"
if [ ! -s "$notices" ]; then
    echo "Missing MyDrop-NOTICES.txt. Extract the complete ZIP first." >&2
    exit 1
fi
mkdir -p "$bin_dir"
temp=$(mktemp "$bin_dir/.mydrop.XXXXXX")
trap 'unlink "$temp"' EXIT
cp "$source_file" "$temp"
chmod 755 "$temp"
notice_temp=$(mktemp "$bin_dir/.mydrop.XXXXXX")
trap 'unlink "$temp"; unlink "$notice_temp"' EXIT
cp "$notices" "$notice_temp"
chmod 644 "$notice_temp"
target="$bin_dir/MyDrop-NOTICES.txt"
if [ -e "$target" ] || [ -L "$target" ]; then
    echo "An installation already exists at $target. No files changed." >&2
    exit 1
fi
ln "$notice_temp" "$target"
if ! ln "$temp" "$destination"; then
    unlink "$target"
    exit 1
fi
echo "Installed $destination"
case ":$PATH:" in
    *":$bin_dir:"*) ;;
    *) echo "Add $bin_dir to your PATH to run mydrop from any directory." ;;
esac

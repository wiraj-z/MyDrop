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
mkdir -p "$bin_dir"
temp=$(mktemp "$bin_dir/.mydrop.XXXXXX")
trap 'unlink "$temp"' EXIT
cp "$source_file" "$temp"
chmod 755 "$temp"
ln "$temp" "$destination"
echo "Installed $destination"
case ":$PATH:" in
    *":$bin_dir:"*) ;;
    *) echo "Add $bin_dir to your PATH to run mydrop from any directory." ;;
esac

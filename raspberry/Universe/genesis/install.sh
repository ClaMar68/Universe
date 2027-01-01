#!/bin/bash
set -eu
source_dir="$(cd -- "$(dirname -- "$0")" && pwd)"
target_dir="$HOME/Universe/genesis"
if [ -n "${1:-}" ]; then
    target_dir="$1"
fi
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3,10) else "Python 3.10 or later is required")'
if [ ! -f "$source_dir/genesis/population.py" ] || [ ! -f "$source_dir/requirements.txt" ]; then
    printf '%s\n' 'Genesis: incomplete Raspberry source directory.' >&2
    exit 1
fi
mkdir -p "$target_dir"
target_dir="$(cd -- "$target_dir" && pwd)"
if [ "$source_dir" != "$target_dir" ]; then
    for folder in genesis tests tools; do
        mkdir -p "$target_dir/$folder"
        cp -a -- "$source_dir/$folder/." "$target_dir/$folder/"
    done
    mkdir -p "$target_dir/config"
    for file in "$source_dir"/config/*.json; do
        name="${file##*/}"
        if [ ! -e "$target_dir/config/$name" ]; then
            cp -- "$file" "$target_dir/config/$name"
        fi
    done
    for file in README.md POPULATION.md requirements.txt install.sh start.sh .gitignore; do
        cp -a -- "$source_dir/$file" "$target_dir/$file"
    done
fi
if [ ! -x "$target_dir/.venv/bin/python" ]; then
    python3 -m venv "$target_dir/.venv"
fi
"$target_dir/.venv/bin/python" -m pip install --requirement "$target_dir/requirements.txt"
chmod +x "$target_dir/start.sh" "$target_dir/install.sh"
printf '\nGenesis project: %s\n' "$target_dir"
"$target_dir/start.sh" --check

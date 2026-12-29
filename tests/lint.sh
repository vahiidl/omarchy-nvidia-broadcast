#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."

# Quickshell exposes its shell directory as the qs.* import namespace.
imports=$(mktemp -d)
trap 'rm -rf "$imports"' EXIT
ln -s "${OMARCHY_PATH:-/usr/share/omarchy}/shell" "$imports/qs"
/usr/lib/qt6/bin/qmllint --max-warnings 0 -I "$imports" ./*.qml tests/*.qml

#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
sandbox=$(mktemp -d)
trap 'rm -rf "$sandbox"' EXIT
env -i HOME="$sandbox" XDG_RUNTIME_DIR="$sandbox" LANG=C.UTF-8 PATH=/usr/bin \
  QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software \
  /usr/lib/qt6/bin/qmltestrunner -input tests/tst_slider.qml

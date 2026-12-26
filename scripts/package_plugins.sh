#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DIST_DIR="$REPO_ROOT/dist"
mkdir -p "$DIST_DIR"

package_plugin() {
  local slug="$1"
  local out_zip="$DIST_DIR/${slug}.zip"
  rm -f "$out_zip"
  (
    cd "$REPO_ROOT/wp-plugins"
    zip -rq "$out_zip" "$slug" -x "*.DS_Store"
  )
  echo "Built: $out_zip ($(du -h "$out_zip" | awk '{print $1}'))"
  shasum -a 256 "$out_zip"
}

package_plugin "jakarta-spatial-analytics"
package_plugin "jabodetabek-spatial-analytics"

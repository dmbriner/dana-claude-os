#!/bin/bash
# Print a local HTML file to PDF with headless Chrome. Usage: html2pdf.sh <in.html> <out.pdf>
set -euo pipefail
in="$(cd "$(dirname "$1")" && pwd)/$(basename "$1")"
prof="$(mktemp -d)"; trap 'rm -rf "$prof"' EXIT
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --disable-gpu \
  --user-data-dir="$prof" --no-pdf-header-footer --print-to-pdf="$2" "file://$in" 2>/dev/null
[ -s "$2" ] && echo "saved $2"

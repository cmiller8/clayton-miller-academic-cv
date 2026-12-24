#!/bin/sh
# Build one or more CV versions locally: ./build.sh [full|long|short ...] (default: all three)
set -e
cd "$(dirname "$0")"
for v in ${@:-full long short}; do
  pdflatex -interaction=nonstopmode -halt-on-error cv-$v >/dev/null
  biber --quiet cv-$v
  pdflatex -interaction=nonstopmode -halt-on-error cv-$v >/dev/null
  pdflatex -interaction=nonstopmode -halt-on-error cv-$v >/dev/null
  pages=$(grep -o 'Output written on cv-'$v'.pdf ([0-9]* pages' cv-$v.log | grep -o '[0-9]* pages')
  warn=$(grep -c 'LaTeX Warning\|Package biblatex Warning' cv-$v.log || true)
  echo "cv-$v.pdf: $pages, $warn warnings"
done

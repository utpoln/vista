#!/bin/sh
# Builds Figure 1 from vista_architecture.tex: vector PDF (fonts embedded), SVG, and 600-dpi PNG.
# Needs pdflatex (TikZ) and poppler (pdftocairo, pdftoppm).
set -eu
cd "$(dirname "$0")"
pdflatex -interaction=nonstopmode -halt-on-error vista_architecture.tex >/dev/null
cp vista_architecture.pdf ../vista_architecture.pdf
pdftocairo -svg vista_architecture.pdf ../vista_architecture.svg
pdftoppm -r 600 -png -singlefile vista_architecture.pdf ../vista_architecture
rm -f vista_architecture.aux vista_architecture.log
echo "built ../vista_architecture.{pdf,svg,png}"

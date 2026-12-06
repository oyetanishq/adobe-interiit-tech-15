#!/bin/sh
# Build the data quality report with XeLaTeX. Usage: ./build.sh   (output: data/data_quality_report.pdf)
# Refresh the figures first: apps/api/.venv/bin/python scripts/audit/figures.py
set -e
cd "$(dirname "$0")"
export PATH="/Library/TeX/texbin:$PATH"
mkdir -p build
for i in 1 2; do
  xelatex -interaction=nonstopmode -halt-on-error -output-directory=build main.tex > build/xelatex-$i.stdout 2>&1 || { tail -40 build/xelatex-$i.stdout; exit 1; }
done
cp build/main.pdf ../../data/data_quality_report.pdf
grep -E "LaTeX Warning|Overfull \\\\hbox \([0-9]{2,}" build/xelatex-2.stdout | sort | uniq -c | head -20 || true
echo "built: data/data_quality_report.pdf ($(pdfinfo ../../data/data_quality_report.pdf 2>/dev/null | awk '/Pages/{print $2}') pages)"

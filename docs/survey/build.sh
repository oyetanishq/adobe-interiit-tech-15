#!/bin/sh
# Build the student survey summary with XeLaTeX. Usage: ./build.sh   (output: data/survey_summary.pdf)
set -e
cd "$(dirname "$0")"
export PATH="/Library/TeX/texbin:$PATH"
mkdir -p build
for i in 1 2; do
  xelatex -interaction=nonstopmode -halt-on-error -output-directory=build main.tex > build/xelatex-$i.stdout 2>&1 || { tail -40 build/xelatex-$i.stdout; exit 1; }
done
cp build/main.pdf ../../data/survey_summary.pdf
grep -E "LaTeX Warning|Overfull \\\\[hv]box" build/xelatex-2.stdout | sort | uniq -c | head -20 || true
echo "built: data/survey_summary.pdf ($(pdfinfo ../../data/survey_summary.pdf 2>/dev/null | awk '/Pages/{print $2}') pages)"

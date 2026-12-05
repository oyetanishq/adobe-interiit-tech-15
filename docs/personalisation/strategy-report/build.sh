#!/bin/sh
# Build the report with XeLaTeX. Usage: ./build.sh   (output: kibo-personalisation-strategy.pdf)
set -e
cd "$(dirname "$0")"
export PATH="/Library/TeX/texbin:$PATH"
mkdir -p build build/sections build/figures
xelatex -interaction=nonstopmode -halt-on-error -output-directory=build main.tex > build/xelatex-1.stdout 2>&1 || { tail -40 build/xelatex-1.stdout; exit 1; }
if grep -q '\\citation' build/main.aux 2>/dev/null; then
  ( cd build && BIBINPUTS="..:" BSTINPUTS="..:" bibtex main > bibtex.stdout 2>&1 ) || { tail -30 build/bibtex.stdout; exit 1; }
fi
xelatex -interaction=nonstopmode -halt-on-error -output-directory=build main.tex > build/xelatex-2.stdout 2>&1 || { tail -40 build/xelatex-2.stdout; exit 1; }
xelatex -interaction=nonstopmode -halt-on-error -output-directory=build main.tex > build/xelatex-3.stdout 2>&1 || { tail -40 build/xelatex-3.stdout; exit 1; }
cp build/main.pdf kibo-personalisation-strategy.pdf
grep -E "LaTeX Warning: (Reference|Citation)|Overfull \\\\hbox \([0-9]{2,}" build/xelatex-3.stdout | sort | uniq -c | sort -rn | head -40 || true
echo "built: $(pwd)/kibo-personalisation-strategy.pdf ($(pdfinfo kibo-personalisation-strategy.pdf 2>/dev/null | awk '/Pages/{print $2}') pages)"

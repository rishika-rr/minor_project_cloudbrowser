# Build the report: regenerate figures/tables from repo data, then compile the PDF.
#   make           -> figures + pdf
#   make figures   -> regenerate figures, stats.json, tables (reads only real repo data)
#   make pdf       -> compile main.pdf (runs bibtex + reruns via latexmk)
#   make clean     -> remove LaTeX aux files

all: figures pdf

figures:
	python figures/make_figures.py

pdf:
	latexmk -pdf -interaction=nonstopmode main.tex

clean:
	latexmk -C
	rm -f main.bbl main.run.xml

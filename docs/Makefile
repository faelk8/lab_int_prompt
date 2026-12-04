PYTHON ?= python3
SPHINXBUILD ?= $(PYTHON) -m sphinx
SPHINXOPTS ?=
SOURCEDIR = source
BUILDDIR = build

.PHONY: help html clean live catalog

catalog:
	@if [ -f build_catalog.py ]; then $(PYTHON) build_catalog.py; fi

help:
	$(SPHINXBUILD) -M help "$(SOURCEDIR)" "$(BUILDDIR)" $(SPHINXOPTS)

html: catalog
	$(SPHINXBUILD) -b html "$(SOURCEDIR)" "$(BUILDDIR)/html" $(SPHINXOPTS)

clean:
	$(SPHINXBUILD) -M clean "$(SOURCEDIR)" "$(BUILDDIR)" $(SPHINXOPTS)

live:
	$(PYTHON) -m sphinx_autobuild "$(SOURCEDIR)" "$(BUILDDIR)/html"

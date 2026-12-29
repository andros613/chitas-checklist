# Build monthly Chitas checklist PDFs from one Hebcal snapshot per month.
#   make                      # default months below
#   make YEAR=5787 MONTHS="adar_ii nissan"
#   make publish              # also copy PDFs to web/public/pdfs/
YEAR   ?= 5787
MONTHS ?= tevet shevat adar_i

.PHONY: all publish test lint

all:
	uv run src/make_month.py $(YEAR) $(MONTHS)

publish:
	uv run src/make_month.py $(YEAR) $(MONTHS) --publish

test:
	uv run pytest -q

lint:
	uv run ruff check src tests

PYTHON ?= python
.PHONY: replay test demo
replay:
	$(PYTHON) acquire.py
	$(PYTHON) planner.py
test:
	$(PYTHON) -m unittest discover -s tests -v
demo:
	$(PYTHON) review.py 2024-10-12

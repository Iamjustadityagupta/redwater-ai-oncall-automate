PYTHON ?= python3
.PHONY: start test benchmark
start:
	$(PYTHON) start.py
test:
	$(PYTHON) -m pytest -q
benchmark:
	$(PYTHON) evaluation/run_hackathon_benchmark.py

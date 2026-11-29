PYTHON ?= python
.PHONY: demo test dashboard api doctor

demo:
	$(PYTHON) -m oncall demo
test:
	$(PYTHON) -m unittest discover -s tests
dashboard:
	$(PYTHON) start.py
api:
	$(PYTHON) -m apps.public-api.serve
doctor:
	$(PYTHON) -m oncall doctor

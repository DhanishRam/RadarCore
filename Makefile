PYTHON ?= $(if $(wildcard $(HOME)/AutoCore/.venv/bin/python),$(HOME)/AutoCore/.venv/bin/python,python3)
export PYTHON
export PYTHONDONTWRITEBYTECODE=1
PY = "$(PYTHON)" -B
.PHONY: doctor build smoke vectors reference test dsp-test detect-test stress demo replay verify package
doctor:
	@bash tools/doctor.sh
build:
	$(PY) tools/build.py
smoke: build
	$(PY) tests/test_boot.py
vectors:
	$(PY) tools/fixtures.py
reference: vectors
	$(PY) tools/reference.py
test:
	$(PY) -m unittest discover -s tests -v
	bash tests/portable.sh
dsp-test: build
	$(PY) tests/test_dsp.py
detect-test: build
	$(PY) tests/test_detection.py
stress: build
	$(PY) tests/test_faults.py
demo: build
	$(PY) tools/demo.py
	$(PY) tools/replay.py
	@$(MAKE) replay
replay:
	@test -s dist/RadarCore_Replay.html && echo "Open $(CURDIR)/dist/RadarCore_Replay.html in a browser. Offline recording. No process left running."
verify:
	$(PY) tools/release.py verify
package:
	$(PY) tools/release.py package

.PHONY: record clip quality qualify measured instructions regression hybrid field analyze-arm
regression: build
	$(PY) tools/regression.py
hybrid: build
	$(PY) tools/hybrid.py
field:
	$(PY) tools/field.py
analyze-arm: build
	$(PY) tools/analyze_arm.py
quality:
	$(PY) tests/quality.py
qualify: build
	$(PY) tools/qualify.py
measured: build
	$(PY) tools/measured.py
instructions: build
	$(PY) tools/instructions.py
record:
	$(PY) tools/release.py record
clip:
	$(PY) tools/replay.py --clip-frames build/clip
	swift -module-cache-path build/swift-cache tools/capture.swift dist/RadarCore_Replay.html build/clip dist/RadarCore_Demo.gif

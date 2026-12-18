PYTHON := $(HOME)/.venvs/warframe-helper/bin/python
PYTEST := $(HOME)/.venvs/warframe-helper/bin/pytest
RUFF := $(HOME)/.venvs/warframe-helper/bin/ruff
PYTHONPATH := engine/python

.PHONY: doctor sync test wasm web-build serve lint pack-demo

doctor:
	PYTHONPATH=$(PYTHONPATH) $(PYTHON) -m wf_helper.cli doctor

sync:
	PYTHONPATH=$(PYTHONPATH) $(PYTHON) -m wf_helper.cli sync

wasm:
	cd engine/rust-sim && wasm-pack build --target web --out-dir ../../apps/web/src/wasm

web-build:
	cd apps/web && pnpm build

serve:
	PYTHONPATH=$(PYTHONPATH) $(PYTHON) -m wf_helper.cli serve

test:
	PYTHONPATH=$(PYTHONPATH) $(PYTEST) -v
	cd engine/rust-sim && cargo test && cargo check --target wasm32-unknown-unknown

lint:
	$(RUFF) check engine/python

pack-demo:
	PYTHONPATH=$(PYTHONPATH) $(PYTHON) -m wf_helper.cli pack-demo

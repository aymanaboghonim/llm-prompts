# The same checks run here and in CI.
.PHONY: check test files plugins secrets

check: test files plugins secrets

test:
	python3 -m unittest discover -s tests

files:
	python3 scripts/check.py files

plugins:
	python3 scripts/check_plugins.py $(PLUGIN_FLAGS)

secrets:
	scripts/secrets-scan.sh

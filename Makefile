# The same checks run here and in CI.
.PHONY: setup check without-names test files plugins secrets names

# Run the checks before each push. Turn it on once in each clone.
setup:
	git config core.hooksPath .githooks

check: names without-names

# CI runs the two halves as two steps, so that only the names check can read the list.
without-names: test files plugins secrets

test:
	python3 -m unittest discover -s tests

files:
	python3 scripts/check.py files

plugins:
	python3 scripts/check_plugins.py $(PLUGIN_FLAGS)

secrets:
	scripts/secrets-scan.sh

names:
	python3 scripts/private-names.py repo

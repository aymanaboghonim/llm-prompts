# The same checks run here and in CI.
.PHONY: setup check without-names test files plugins secrets names site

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

# Build the docs site into _site/. It installs the pinned tools in a folder of its own.
site:
	python3 scripts/docs_site.py build

names:
	python3 scripts/private-names.py repo

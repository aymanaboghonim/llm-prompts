# The same checks run here and in CI.
.PHONY: setup check test files secrets names

# Run the checks before each push. Turn it on once in each clone.
setup:
	git config core.hooksPath .githooks

check: test files secrets names

test:
	python3 -m unittest discover -s tests

files:
	python3 scripts/check.py files

secrets:
	scripts/secrets-scan.sh

names:
	python3 scripts/private-names.py repo

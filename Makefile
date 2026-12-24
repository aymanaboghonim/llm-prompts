# The same checks run here and in CI.
.PHONY: check test files secrets

check: test files secrets

test:
	python3 -m unittest discover -s tests

files:
	python3 scripts/check.py files

secrets:
	scripts/secrets-scan.sh

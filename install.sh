#!/usr/bin/env bash
# BloomIndex setup: test runner + console entry point. Installs, verifies, exits.
# Never starts a server, never prompts, never needs sudo.
set -euo pipefail
cd "$(dirname "$0")"

PY="${PYTHON:-python3}"

echo "==> Upgrading pip, setuptools and wheel"
"$PY" -m pip install --upgrade pip setuptools wheel

echo "==> Installing dependencies from requirements.txt"
"$PY" -m pip install -r requirements.txt

echo "==> Installing the bloomindex console script"
"$PY" -m pip install --no-build-isolation -e .

echo "==> Verifying the package imports and the bundled dataset loads"
"$PY" -c "import bloomindex; assert len(bloomindex.SOURCES) >= 24, 'dataset incomplete'; print('bloomindex', bloomindex.__version__, 'with', len(bloomindex.SOURCES), 'bloom sources')"

cat <<'EOF'

Setup complete.
  Try it : bloomindex --help
  Demo   : sh demo.sh          (seeds a throw-away store, runs every command)
  Tests  : python3 -m pytest
The note store is created on first use in ~/.bloomindex (override with
--data-dir PATH or BLOOMINDEX_HOME). No environment file is needed.
EOF

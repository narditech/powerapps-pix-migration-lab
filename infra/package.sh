#!/usr/bin/env bash
# Builds dist/python.zip and dist/csharp.zip, ready for config-zip.
set -euo pipefail
cd "$(dirname "$0")/.."
rm -rf dist && mkdir -p dist/python

cp functions/python/{function_app.py,pix_api.py,sql_ledger.py,host.json,requirements.txt} \
   src/pix_rules.py functions/sql/schema.sql dist/python/
(cd dist/python && zip -qr ../python.zip .)

dotnet publish functions/csharp -c Release -o dist/csharp --nologo -v quiet
(cd dist/csharp && zip -qr ../csharp.zip .)
ls -l dist/*.zip

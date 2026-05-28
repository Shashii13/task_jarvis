#!/usr/bin/env bash
set -euo pipefail

cd frontend
python3 -m http.server 5173

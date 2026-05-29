#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

echo "Creating conda environment 'LangC' (Python 3.11)..."
conda create -n LangC python=3.11 -y

echo "Installing packages..."
conda run -n LangC pip install -r requirements.txt

echo ""
echo "Done. Activate with:  conda activate LangC"
echo "Then index data:      scripts/index.sh"

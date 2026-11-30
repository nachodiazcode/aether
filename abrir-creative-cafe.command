#!/bin/zsh
cd "$(dirname "$0")"
exec .venv/bin/python -m aether "$PWD/data/creative-cafe.aether.json"

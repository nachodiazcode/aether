#!/bin/zsh
cd "$(dirname "$0")"
exec .venv/bin/python -m aether "$PWD/data/projects/Lofi Chill for Inspiration HQ.aether"

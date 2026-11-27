#!/bin/sh
# Automated tests. Synthetic transcripts only; uses an in-process fake Ollama,
# so no model and no network are needed.
cd "$(dirname "$0")/.." && exec /usr/bin/python3 -m unittest discover -s tests -v "$@"

#!/bin/sh
# Plugin hooks can have a shorter PATH than an interactive login shell.
set -eu
cd "$(dirname "$0")"
for py in python3 /opt/homebrew/bin/python3 /usr/local/bin/python3 python3.14 python3.13 python3.12 python3.11; do
    if "$py" -c 'import tomllib' 2>/dev/null; then
        exec "$py" manage.py "$@"
    fi
done
echo "Herdr Agent Status needs Python 3.11 or newer." >&2
exit 1

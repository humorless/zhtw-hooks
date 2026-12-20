#!/bin/sh
# Find a Python 3 and run bin/zhtw-hooks.py with it. No Python: let the write through.
script="${0%/*}/../bin/zhtw-hooks.py"

is_py3() {
  case "$("$@" --version 2>&1)" in
    "Python 3"*) return 0 ;;
  esac
  return 1
}

if is_py3 python3; then
  exec python3 "$script" "$@"
elif is_py3 python; then
  exec python "$script" "$@"
elif is_py3 py -3; then
  exec py -3 "$script" "$@"
fi
exit 0

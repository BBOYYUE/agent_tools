#!/bin/sh
set -eu

case "$(uname -s 2>/dev/null || true)" in
    MINGW*|MSYS*|CYGWIN*|Windows_NT)
        printf '%s\n' 'Agent Tools currently supports macOS and Linux only; native Windows is not supported yet.' >&2
        exit 1
        ;;
esac

cd "$(git rev-parse --show-toplevel)"
if python3 -B -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
    exec python3 -B -m agent_tools bootstrap
fi

runtime="$HOME/.local/share/agent-tools"
python="$runtime/bin/python3.12"
if [ ! -x "$python" ]; then
    if command -v uv >/dev/null 2>&1; then
        uv=uv
    else
        uv="$runtime/bin/uv"
        if [ ! -x "$uv" ]; then
            installer=$(mktemp)
            trap 'rm -f "$installer"' EXIT
            curl -fsSL https://astral.sh/uv/install.sh -o "$installer"
            UV_INSTALL_DIR="$runtime/bin" UV_NO_MODIFY_PATH=1 sh "$installer" >&2
        fi
    fi
    UV_PYTHON_BIN_DIR="$runtime/bin" UV_PYTHON_INSTALL_DIR="$runtime/python" \
        "$uv" --no-config python install 3.12 >&2
fi

"$python" -B -m agent_tools bootstrap

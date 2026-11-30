#!/usr/bin/env bash
# One-step setup for Sonic Phoenix (Linux/macOS, x86_64).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

UV_BIN="${UV_BIN:-}"
if [ -z "$UV_BIN" ]; then
  if command -v uv >/dev/null 2>&1; then
    UV_BIN="$(command -v uv)"
  elif [ -x "$HOME/.local/bin/uv" ]; then
    UV_BIN="$HOME/.local/bin/uv"
  elif [ -x "$ROOT/.tools/uv" ]; then
    UV_BIN="$ROOT/.tools/uv"
  else
    mkdir -p "$ROOT/.tools"
    case "$(uname -s)-$(uname -m)" in
      Linux-x86_64)
        curl -fsSL https://github.com/astral-sh/uv/releases/latest/download/uv-x86_64-unknown-linux-gnu.tar.gz \
          | tar -xz -C "$ROOT/.tools" --strip-components=1 uv
        ;;
      Darwin-arm64)
        curl -fsSL https://github.com/astral-sh/uv/releases/latest/download/uv-aarch64-apple-darwin.tar.gz \
          | tar -xz -C "$ROOT/.tools" --strip-components=1 uv
        ;;
      *)
        echo "Install uv manually from https://docs.astral.sh/uv/ and re-run." >&2
        exit 1
        ;;
    esac
    UV_BIN="$ROOT/.tools/uv"
  fi
fi

echo "==> Installing Python 3.12 (managed by uv)"
"$UV_BIN" python install 3.12

echo "==> Creating .venv"
"$UV_BIN" venv "$ROOT/.venv" --python 3.12

echo "==> Installing requirements"
"$UV_BIN" pip install --python "$ROOT/.venv/bin/python" -r "$ROOT/requirements.txt"

echo "==> Checking configuration"
"$ROOT/.venv/bin/python" "$ROOT/config.py"

echo "==> Ensuring data directories exist"
"$ROOT/.venv/bin/python" - <<'PY'
import config
for path in (config.DATA_DIR, config.SORTED_ROOT, config.DUPLICATES_STAGING, config.UNIDENTIFIED_DIR):
    path.mkdir(parents=True, exist_ok=True)
    print("OK", path)
PY

if [ -f "$ROOT/.env" ]; then
  chmod 600 "$ROOT/.env"
  echo "==> Secured .env permissions (600)"
fi

echo "Setup complete. Activate with: source $ROOT/.venv/bin/activate"

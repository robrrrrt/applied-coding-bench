#!/bin/sh
# Provision an unshared, named Tart clone. Dependencies are baked into the
# base before any authoring session so the offline mode uses the same tools.
set -eu
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:$PATH"
test "$(id -u)" != 0
sudo -n true
case "$(uname -s)-$(uname -m)" in
    Linux-aarch64)
        platform=linux-arm64
        sha=50c305fcb8912851ce774429131d94ed6f84edbe3d8d0ed7a59dade5d893acc0
        sudo -n apt-get update
        sudo -n env DEBIAN_FRONTEND=noninteractive apt-get install -y ca-certificates curl git build-essential python3-venv dotnet-sdk-8.0 openssh-server
        dotnet --version
        python=python3
        ;;
    Darwin-arm64)
        platform=darwin-arm64
        sha=5b8214f8f082f3187420b27b4063b9b4f4d9412cd66ea436d6d1966ad582700f
        case "$(sw_vers -productVersion)" in 27.*) ;; *) exit 2 ;; esac
        sw_vers
        xcodebuild -version
        xcrun --sdk macosx --show-sdk-version
        xcrun --find clang
        python=python3
        if ! "$python" -c 'import sys; assert sys.version_info >= (3,10)' 2>/dev/null; then
            brew install python@3.12
            python=/opt/homebrew/opt/python@3.12/bin/python3.12
        fi
        ;;
    *) echo "Unexpected guest platform" >&2; exit 2 ;;
esac
install_dir="$HOME/.acb"
mkdir -p "$install_dir/bin"
version=2.1.332
curl --fail --location --retry 2 "https://downloads.claude.ai/claude-code-releases/$version/$platform/claude" -o "$install_dir/bin/claude"
"$python" - "$install_dir/bin/claude" "$sha" <<'PY'
import hashlib
import sys
h = hashlib.sha256()
with open(sys.argv[1], "rb") as f:
    for chunk in iter(lambda: f.read(1048576), b""):
        h.update(chunk)
if h.hexdigest() != sys.argv[2]:
    sys.exit("Claude Code binary checksum mismatch")
print("Claude Code SHA-256", h.hexdigest())
PY
chmod 755 "$install_dir/bin/claude"
test "$("$install_dir/bin/claude" --version)" = "$version (Claude Code)"
"$python" -m venv "$install_dir/venv"
"$install_dir/venv/bin/python" -m pip install --disable-pip-version-check 'Pillow==11.3.0'
"$install_dir/venv/bin/python" --version
git --version
uname -srm

#!/bin/bash
# Install the host launch tools. The VM images contain their own compilers and agent.
set -euo pipefail
if [[ "$(uname -s)/$(uname -m)" != Darwin/arm64 ]]; then
    echo "An Apple silicon Mac is required to run the guests." >&2
    exit 1
fi
command -v brew >/dev/null || { echo "Install Homebrew for Apple silicon first." >&2; exit 1; }
xcode-select -p >/dev/null || { echo "Install the Xcode command-line tools first (xcode-select --install)." >&2; exit 1; }
export HOMEBREW_NO_AUTO_UPDATE=1
brew tap openai/tools
tap=$(brew --repo openai/tools)
recorded=ef75479218a9a59fa306dfeffefc8c9a8bff6d9a
if ! git -C "$tap" cat-file -e "$recorded^{commit}" 2>/dev/null; then
    git -C "$tap" fetch origin "$recorded"
fi
git -C "$tap" diff --quiet "$recorded" -- Formula/tart.rb Formula/softnet.rb || {
    echo "Tart or softnet formula differs from the pinned revision, or the tap lacks that revision. Inspect the tap before installing." >&2
    exit 1
}
brew trust --formula openai/tools/softnet
brew trust --formula openai/tools/tart
brew install python@3.12 openai/tools/tart
tart --version
softnet --version
controller="$(brew --prefix python@3.12)/bin/python3.12"
"$controller" --version
root=$(cd "$(dirname "$0")/.." && pwd)
"$controller" - "$root/environment/environment.json" <<'PYHASH'
import hashlib
import json
from pathlib import Path
import shutil
import sys

pins = json.loads(Path(sys.argv[1]).read_text())["reference_runtime"]["virtualization"]
for command in ("tart", "softnet"):
    with Path(shutil.which(command)).open("rb") as binary:
        actual = hashlib.file_digest(binary, "sha256").hexdigest()
    if actual != pins[command + "_sha256"]:
        sys.exit(f"{command} binary differs from the measured pin: {actual}")
PYHASH

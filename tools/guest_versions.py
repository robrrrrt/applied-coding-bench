"""Print the measured toolchain from inside an already provisioned guest."""

import hashlib
import json
import platform
from pathlib import Path
import subprocess

import PIL


def version(*cmd):
    return subprocess.check_output(cmd, text=True, stderr=subprocess.STDOUT).strip()


def main():
    claude = Path.home() / ".acb/bin/claude"
    with claude.open("rb") as stream:
        sha = hashlib.sha256()
        for chunk in iter(lambda: stream.read(4 * 1024**2), b""):
            sha.update(chunk)
    data = {"kernel": version("uname", "-srm"), "claude": version(claude, "--version"),
            "claude_sha256": sha.hexdigest(), "python": platform.python_version(), "pillow": PIL.__version__,
            "git": version("git", "--version"), "openssh": version("ssh", "-V"),
            "bash": version("/bin/bash", "--version").splitlines()[0]}
    if platform.system() == "Darwin":
        data.update(macos=version("sw_vers", "-productVersion"), build=version("sw_vers", "-buildVersion"),
                    xcode=version("xcodebuild", "-version"), sdk=version("xcrun", "--sdk", "macosx", "--show-sdk-version"),
                    compiler=version("xcrun", "--sdk", "macosx", "clang", "--version").splitlines()[0])
    else:
        data.update(os_release=platform.freedesktop_os_release()["PRETTY_NAME"], compiler=version("cc", "--version").splitlines()[0],
                    dotnet_sdk=version("dotnet", "--version"), dotnet_runtimes=version("dotnet", "--list-runtimes"),
                    libc=version("getconf", "GNU_LIBC_VERSION"))
        packages = ("gcc-13", "libc6", "libc6-dev", "build-essential", "dotnet-sdk-8.0", "dotnet-runtime-8.0",
                    "git", "ca-certificates", "curl", "openssh-server", "python3-venv")
        data["packages"] = dict(line.split("\t") for line in version(
            "dpkg-query", "-W", "-f=${Package}\\t${Version}\\n", *packages).splitlines())
    print(json.dumps(data, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()

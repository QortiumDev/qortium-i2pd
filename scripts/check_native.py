"""Staging only. Match the native host, then test the exact archived executable."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tarfile
import tempfile
import zipfile

from package_router import TARGETS, package


def check_host(target):
    system = {"Linux": "linux", "Windows": "windows", "Darwin": "macos"}[platform.system()]
    machine = platform.machine().lower()
    arch = {"amd64": "x86_64", "x86_64": "x86_64", "arm64": "arm64", "aarch64": "arm64"}[machine]
    runner = os.environ.get("RUNNER_ARCH")
    if runner and runner != {"x86_64": "X64", "arm64": "ARM64"}[arch]:
        raise RuntimeError(f"Runner architecture {runner} differs from Python {arch}")
    if system == "macos" and subprocess.check_output(
        ["sysctl", "-in", "sysctl.proc_translated"], text=True
    ).strip() == "1":
        raise RuntimeError("Rosetta is not a native run")
    if system == "linux" and arch == "arm64":
        arch = "aarch64"
    if target != f"{system}-{arch}":
        raise RuntimeError(f"Expected a native {target} runner, got {system}-{arch}")
    print(f"Host matches {target}", flush=True)


def unpack(asset, dest):
    # Only accept the single regular file we just packaged. Never extract paths.
    if asset.suffix == ".zip":
        name = "i2pd.exe"
        with zipfile.ZipFile(asset) as z:
            if z.namelist() != [name] or z.getinfo(name).external_attr >> 16 != 0o100755:
                raise ValueError("unexpected zip payload")
            data = z.read(name)
    else:
        name = "i2pd"
        with tarfile.open(asset, "r:gz") as t:
            if t.getnames() != [name] or not t.getmember(name).isfile() or t.getmember(name).mode != 0o755:
                raise ValueError("unexpected tar payload")
            data = t.extractfile(name).read()
    binary = dest / name
    with binary.open("xb") as stream:
        stream.write(data)
    binary.chmod(0o755)
    return binary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", choices=TARGETS)
    parser.add_argument("--host-only", action="store_true")
    parser.add_argument("--builds", type=Path, default=Path("out"))
    parser.add_argument("--output", type=Path, default=Path("verified"))
    args = parser.parse_args()
    check_host(args.target)
    if args.host_only:
        return

    version = os.environ["I2PD_VERSION"]
    build = args.builds / args.target
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        asset = package(build, root, args.target, version + "-q1")
        binary = unpack(asset, root)
        if binary.read_bytes() != (build / binary.name).read_bytes():
            raise ValueError("archived binary differs from build")
        test = Path(__file__).with_name("test-log-rotation.py")
        subprocess.run([sys.executable, "-B", str(test), str(binary), "--expected-version", version],
                       check=True, timeout=180)
        receipt = {
            "target": args.target,
            "source": os.environ.get("GITHUB_SHA", "local"),
            "asset": asset.name,
            "bytes": asset.stat().st_size,
            "sha256": hashlib.sha256(asset.read_bytes()).hexdigest(),
            "binarySha256": hashlib.sha256(binary.read_bytes()).hexdigest(),
            "nativeStartupAndLogTest": "pass",
        }
        args.output.mkdir(exist_ok=True, parents=True)
        with (args.output / asset.name).open("xb") as out:
            out.write(asset.read_bytes())
        with (args.output / (args.target + ".json")).open("x", encoding="utf-8") as out:
            json.dump(receipt, out, indent=2)
            out.write("\n")
        print(json.dumps(receipt))


if __name__ == "__main__":
    main()

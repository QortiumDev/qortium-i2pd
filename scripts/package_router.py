#!/usr/bin/env python3
"""Package one checked i2pd build. Only the five-target workflow emits a manifest."""

import argparse
import gzip
import hashlib
import io
from pathlib import Path
import re
import struct
import tarfile
import zipfile


TARGETS = ("linux-x86_64", "linux-aarch64", "macos-x86_64", "macos-arm64", "windows-x86_64")


def check_target(data: bytes, target: str) -> None:
    """Reject mixed-up build outputs before labelling an archive for Home."""
    if target.startswith("linux-"):
        # Little-endian ELF64. A portable musl executable needs no loader.
        machine = 62 if target == "linux-x86_64" else 183
        if data[:6] != b"\x7fELF\x02\x01" or struct.unpack_from("<HH", data, 16) != (2, machine):
            raise ValueError(f"expected a {target} executable")
        offset, = struct.unpack_from("<Q", data, 32)
        size, count = struct.unpack_from("<HH", data, 54)
        if size != 56 or not count or offset + count * size > len(data):
            raise ValueError("invalid ELF program headers")
        types = {struct.unpack_from("<I", data, offset + i * size)[0] for i in range(count)}
        if 1 not in types or types.intersection({2, 3}):  # PT_LOAD, PT_DYNAMIC, PT_INTERP
            raise ValueError("expected a static Linux executable")
    elif target.startswith("macos-"):
        cpu = 0x01000007 if target == "macos-x86_64" else 0x0100000C
        magic, actual_cpu, _, file_type = struct.unpack_from("<IIII", data)
        if (magic, actual_cpu, file_type) != (0xFEEDFACF, cpu, 2):
            raise ValueError(f"expected a {target} Mach-O executable")
    elif target == "windows-x86_64":
        offset, = struct.unpack_from("<I", data, 60)
        if (data[:2] != b"MZ" or data[offset:offset + 6] != b"PE\0\0\x64\x86"
                or data[offset + 24:offset + 26] != b"\x0b\x02"):
            raise ValueError("expected a Windows x86-64 PE32+ executable")
    else:
        raise ValueError("unsupported target")


def package(build: Path, output: Path, target: str, version: str) -> Path:
    match = re.fullmatch(r"(\d+\.\d+\.\d+)-q[1-9][0-9]*", version, re.ASCII)
    if not match:
        raise ValueError("invalid Qortium version")
    windows = target == "windows-x86_64"
    name = "i2pd.exe" if windows else "i2pd"
    binary = build / name
    sums = build / (name + ".sha256")
    for path in (binary, sums):
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"expected a regular file at {path}")
    data = binary.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    # Accept both shasum and MSYS2 sha256sum, including CRLF and binary mode.
    checksum = sums.read_text(encoding="ascii").removesuffix("\n")
    if checksum not in (f"{digest}  {name}", f"{digest} *{name}"):
        raise ValueError(f"wrong build checksum or filename for {target}")
    check_target(data, target)
    # A sanity check against stale binaries. Native CI also runs --version.
    if b"\0" + match[1].encode("ascii") + b"\0" not in data:
        raise ValueError(f"missing embedded i2pd {match[1]} version")

    # Ignore host ownership, timestamps and permission loss in artifact transit.
    archive = io.BytesIO()
    if windows:
        extension = "zip"
        with zipfile.ZipFile(archive, "w") as bundle:
            info = zipfile.ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o100755 << 16
            bundle.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)
    else:
        extension = "tar.gz"
        with gzip.GzipFile(fileobj=archive, mode="wb", mtime=0) as compressed:
            with tarfile.open(fileobj=compressed, mode="w", format=tarfile.USTAR_FORMAT) as bundle:
                member = tarfile.TarInfo(name)
                member.mode = 0o755
                member.size = len(data)
                bundle.addfile(member, io.BytesIO(data))

    output.mkdir(exist_ok=True, parents=True)
    asset = output / f"i2pd-{version}-{target}.{extension}"
    with asset.open("xb") as stream:
        stream.write(archive.getbuffer())
    return asset


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--target", choices=TARGETS, required=True)
    parser.add_argument("--version", required=True)
    args = parser.parse_args()
    try:
        print(package(**vars(args)).name)
    except (OSError, ValueError, struct.error) as error:
        parser.error(str(error))

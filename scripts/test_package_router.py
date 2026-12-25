"""Archive contract tests with synthetic headers. No executable is run."""

import hashlib
import os
from pathlib import Path
import struct
import tarfile
import tempfile
import unittest
import zipfile

from package_router import package


class PackageTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.build = Path(temp.name)
        self.output = self.build / "output"

    def stage(self, data, name="i2pd"):
        binary = self.build / name
        binary.write_bytes(data)
        binary.chmod(0o644)
        digest = hashlib.sha256(data).hexdigest()
        (self.build / (name + ".sha256")).write_bytes(f"{digest} *{name}\r\n".encode())
        return binary

    def test_unix(self):
        data = struct.pack("<IIII", 0xFEEDFACF, 0x0100000C, 0, 2) + b"\0" + b"3.0.0\0"
        binary = self.stage(data)
        args = ("macos-arm64", "3.0.0-q1")
        archive = package(self.build, self.output, *args)
        self.assertEqual(archive.name, "i2pd-3.0.0-q1-macos-arm64.tar.gz")
        self.assertEqual(list(self.output.iterdir()), [archive])
        with tarfile.open(archive) as bundle:
            self.assertEqual(bundle.getnames(), ["i2pd"])
            member = bundle.getmember("i2pd")
            self.assertEqual((member.mode, member.mtime), (0o755, 0))
            self.assertEqual(bundle.extractfile(member).read(), data)
        os.utime(binary, (1234, 1234))
        binary.chmod(0o700)
        other = package(self.build, self.build / "other", *args)
        self.assertEqual(other.read_bytes(), archive.read_bytes())
        with self.assertRaises(FileExistsError):
            package(self.build, self.output, *args)
        with self.assertRaisesRegex(ValueError, "Mach-O"):
            package(self.build, self.output, "macos-x86_64", "3.0.0-q1")
        with self.assertRaisesRegex(ValueError, "version"):
            package(self.build, self.output, "macos-arm64", "2.61.0-q1")
        binary.write_bytes(data + b"x")
        with self.assertRaisesRegex(ValueError, "checksum"):
            package(self.build, self.output, *args)

    def test_linux(self):
        data = bytearray(128)
        data[:6] = b"\x7fELF\x02\x01"
        struct.pack_into("<HH", data, 16, 2, 62)
        struct.pack_into("<Q", data, 32, 64)
        struct.pack_into("<HH", data, 54, 56, 1)
        struct.pack_into("<I", data, 64, 1)
        data += b"3.0.0\0"
        self.stage(data)
        args = (self.build, self.output, "linux-x86_64", "3.0.0-q1")
        self.assertTrue(package(*args).is_file())
        with self.assertRaisesRegex(ValueError, "linux-aarch64"):
            package(self.build, self.output, "linux-aarch64", "3.0.0-q1")
        struct.pack_into("<I", data, 64, 3)
        self.stage(data)
        with self.assertRaisesRegex(ValueError, "static"):
            package(*args)

    def test_sidecar_must_identify_the_exact_binary(self):
        data = struct.pack("<IIII", 0xFEEDFACF, 0x01000007, 0, 2) + b"\0" + b"3.0.0\0"
        self.stage(data)
        sidecar = self.build / "i2pd.sha256"
        digest = hashlib.sha256(data).hexdigest()
        args = (self.build, self.output, "macos-x86_64", "3.0.0-q1")
        for name in ["wrong", "i2pd\nextra", "../i2pd"]:
            sidecar.write_text(f"{digest}  {name}\n")
            with self.assertRaisesRegex(ValueError, "checksum"):
                package(*args)
        sidecar.write_text(f"{digest}  i2pd\n")
        self.assertTrue(package(*args).is_file())

    def test_windows(self):
        data = bytearray(100)
        data[:2] = b"MZ"
        struct.pack_into("<I", data, 60, 64)
        data[64:70] = b"PE\0\0\x64\x86"
        data[88:90] = b"\x0b\x02"
        data += b"3.0.0\0"
        self.stage(data, "i2pd.exe")
        archive = package(self.build, self.output, "windows-x86_64", "3.0.0-q1")
        self.assertEqual(archive.name, "i2pd-3.0.0-q1-windows-x86_64.zip")
        with zipfile.ZipFile(archive) as bundle:
            self.assertEqual(bundle.namelist(), ["i2pd.exe"])
            self.assertEqual(bundle.read("i2pd.exe"), data)


if __name__ == "__main__":
    unittest.main()

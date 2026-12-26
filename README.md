# qortium-i2pd

Build and release tooling for the i2pd I2P router binaries consumed by
Qortium Home. This is not a QDN app: it produces platform-specific executables,
checksums, and a release manifest for Home's managed runtime.

The build scripts pin upstream [PurpleI2P/i2pd](https://github.com/PurpleI2P/i2pd)
at version `3.0.0`. Unless `SKIP_GPG=1` is set for a local experiment, each
script imports the r4sas public key from `https://repo.i2pd.xyz/r4sas.gpg` and
verifies that the clean checkout matches the signed tag. The required signing
key fingerprint is `951928BB317024EFD053D73C66F6C87B98EBCFE2`. Only after
verification does the build apply the patches in `patches/`.

Those patches are Qortium-maintained downstream changes. PurpleI2P's repository
explicitly prohibits LLM/AI-generated code in pull requests and LLM/AI-generated
issue text. Do not submit this repository's patches or generated descriptions
upstream.

## Bounded file logging

Upstream i2pd appends to one logfile without rotating it. Qortium's downstream
patch adds two opt-in settings:

- `logfilesize`: maximum size in bytes of the active logfile;
- `logfilecount`: number of rotated files to keep (`.1` is newest).

Both default to `0`, preserving upstream behavior. Rotation runs inside i2pd's
logging thread, so it continues while Qortium Home is closed and uses the same
behavior on Linux, macOS, and Windows. If the first run encounters an oversized
legacy logfile, it retains only a bounded tail in `.1` instead of carrying the
entire unbounded file into the archive set.

Bounded file logs write LF bytes on every platform. This prevents Windows
text mode from expanding a newline to two bytes after the size check.
Existing CRLF data stays intact. The Windows build runs
`scripts/test-log-bytes.cpp` against the patched logger before compiling
the router. It checks exact fit, overflow by one byte and embedded newlines.

The intended Qortium Home configuration is:

```ini
log=file
loglevel=warn
logclftime=true
logfilesize=10485760
logfilecount=5
```

That permits one 10 MiB active file plus five 10 MiB archives, for an
approximately 60 MiB hard bound. Home must opt into these settings when it pins
a release containing this patch; this repository does not modify Home.

## Targets and signing status

| Target | CI path | Binary and signing status |
| --- | --- | --- |
| `linux-x86_64` | `ubuntu-latest`, Alpine 3.20 Docker build | Fully static musl binary; no code-signing step |
| `linux-aarch64` | native `ubuntu-24.04-arm`, Alpine 3.20 Docker build | Fully static musl binary; no code-signing step |
| `windows-x86_64` | `windows-latest` with MSYS2/UCRT64 | Static MinGW build; not Authenticode-signed |
| `macos-arm64` | native `macos-15` runner | Static third-party dependencies, dynamic system `libSystem`; ad-hoc signed by default |
| `macos-x86_64` | native `macos-15-intel` runner | Same dependency model; ad-hoc signed by default |

The macOS script uses `codesign -s -` when no identity is provided. Setting
`MACOS_SIGN_IDENTITY` switches the build to Developer ID signing, but
notarization is not implemented. The repository has no Windows Authenticode
step. The available verification signals are the upstream tag check performed
during each build and the published SHA-256 values; these are not substitutes
for platform code signing.

## Build locally

Linux requires Docker:

```sh
./build/build-linux.sh
```

CI uses MSYS2 UCRT64 for Windows. Local builds also support MINGW64.
The script selects the matching MinGW packages with `pacman`.

```sh
./build/build-windows.sh
```

On Intel macOS, start with the Xcode command line tools, CMake and GnuPG
already available. The native build skips Homebrew and compiles Boost 1.92.0,
OpenSSL 3.5.10 and zlib 1.4 in the temporary build directory. It checks
all three SHA-256 digests before unpacking, checks each required archive's
architecture and checks that CMake selected the private archives. To reuse
source downloads, set `I2PD_DEPS_CACHE` to an absolute directory containing
the three tarballs named in `build/build-static-deps.sh`. Cached files must
pass the same checks. The i2pd checkout and public key still need network access.

The host architecture is the default. Apple Silicon uses Homebrew and
can cross-build x86_64 with Rosetta and an x86_64 Homebrew installation.

```sh
./build/build-macos.sh
TARGET_ARCH=x86_64 ./build/build-macos.sh
```

`I2PD_VERSION` can override the pinned version for a test build. `SKIP_GPG=1`
skips source-tag verification and prints a warning; it is not appropriate for a
release build.

Each script writes under `out/<target>/`:

- Linux and macOS: `i2pd` and `i2pd.sha256`.
- Windows: `i2pd.exe` and `i2pd.exe.sha256`.

## Stage one local archive

After building and testing a native executable, use Python 3.9 or newer to
stage one archive. The following commands use the native Linux x86-64 build.

```sh
python3 scripts/test-log-rotation.py out/linux-x86_64/i2pd --expected-version 3.0.0
python3 scripts/package_router.py out/linux-x86_64 out/staging \
  --target linux-x86_64 --version 3.0.0-q1
sha256sum out/staging/i2pd-3.0.0-q1-linux-x86_64.tar.gz
```

The packager checks the build checksum and filename, executable header and
embedded version string. It normalizes archive metadata so file times, host
ownership and lost executable permissions do not affect the output. Compare
repeated builds with the same Python and compression library versions.
The packager refuses to overwrite an archive. It leaves the build directory
unchanged and emits no release manifest or trust metadata. A matching local
checksum alone cannot establish provenance or native compatibility.

Run `python3 -B scripts/test_package_router.py` for offline tests with
synthetic binary headers.

## CI and releases

`.github/workflows/build.yml` runs the five-target matrix for pull requests,
manual dispatches, and tags matching `*-q*`. Each native job checks the
compiled version, log rotation, and SAM 3.1 and 3.3 with public reseeds
disabled for the test. Release tags must match the source version and a
positive Qortium revision, for example `3.0.0-q1`. After every platform
passes, the release job checks all five binaries against their build
checksums. That job packages Unix targets as
`.tar.gz`, Windows as `.zip`, restores the Unix executable bit, and publishes:

- one archive per target;
- `SHA256SUMS` covering the archives;
- `manifest.json`, mapping each target to its archive and SHA-256 value.

Release tags use `<upstream>-q<revision>`. Increment the Qortium revision when
the packaging changes without changing the upstream i2pd version.

## Smoke-test a release

On Linux or macOS, the smoke script selects the current OS and architecture,
downloads the matching release archive and `manifest.json`, verifies the
archive hash, launches the binary with an isolated data directory, and checks a
SAM v3 handshake on an alternate port:

```sh
./scripts/smoke-release.sh 2.61.0-q1
SAM_PORT=7666 ./scripts/smoke-release.sh 2.61.0-q1
```

The script cleans up its temporary process and data directory when it exits.

## Licensing

i2pd is BSD-3-Clause. This repository's build tooling is 0BSD.

# Changes

## Avoid Homebrew upgrades on the Intel Mac runner

2026-12-25

Use the installed build and verification tools. Build private static
libraries from checksum-verified source archives and reject unexpected
architectures or fallback library paths. Keep the existing source signature,
packaging and native runtime checks.

## Count bounded Windows log output in bytes

2026-12-25

Open bounded file logs in binary append mode so an exact-fit record stays
at 4,096 bytes in the rotation test. Keep unbounded logging unchanged.
Test the patched Windows logger with existing CRLF data, an exact fit,
one byte of overflow and an embedded newline.

## Run five native router checks on the temporary staging branch

2026-12-25

Manual dispatch on this branch checks each native host, packages its build
and starts the extracted router. Only passing archives and their receipts
are retained for a day. No release trigger, release job or signing secrets.
Keep MSYS2 shell scripts on LF line endings for Windows checkouts.
Keep this workflow replacement off the maintenance and default branches.

## Support the UCRT64 build environment on Windows x64

2026-12-25

MSYS2 is phasing out MINGW64 packages. Pick matching toolchain and library
packages for UCRT64 while retaining the original MINGW64 build option.

## Make individual router archives repeatable and check their platforms

2026-12-25

Use the same packaging step locally and in the five-platform build.
Check the binary’s checksum, platform and version before making a download.
Keep file timestamps and ownership from changing the archive, and leave
existing files untouched. Only the full build creates a release manifest.

## Check the native router and all five downloads before release

2026-12-25

Test each build’s version, log rotation and local SAM connections without
waiting for public reseed servers. Reject a mismatched release tag, a
missing platform or a binary that changed during packaging. Only the
release job needs permission to write to the repository.

## Build the managed router from signed i2pd 3.0.0

2026-12-25

Use the same upstream version for Linux, Windows and macOS. Check the
maintainer’s full signing fingerprint and exact source checkout before
applying Qortium’s log rotation patch. Move the Apple Silicon build to
macOS 15 and retain native Intel coverage and the existing deployment floor.
Home can continue using the published 2.61.0-q1 downloads.

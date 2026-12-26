#!/usr/bin/env bash
#
# Build a static i2pd.exe from an MSYS2 UCRT64 or MINGW64 shell.
# The selected environment determines every compiler and library package.
# This build does not perform Authenticode signing.
#
set -euo pipefail

I2PD_VERSION="${I2PD_VERSION:-3.0.0}"
I2PD_REPO="https://github.com/PurpleI2P/i2pd.git"
R4SAS_KEY_URL="https://repo.i2pd.xyz/r4sas.gpg"
SKIP_GPG="${SKIP_GPG:-0}"

case "${MSYSTEM:-}" in
  UCRT64)  prefix=mingw-w64-ucrt-x86_64 ;;
  MINGW64) prefix=mingw-w64-x86_64 ;;
  *) echo "Run in an MSYS2 UCRT64 or MINGW64 shell" >&2; exit 1 ;;
esac

ARCH="x86_64"
REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUTDIR="${REPO_ROOT}/out/windows-${ARCH}"
mkdir -p "$OUTDIR"

echo ">> Building i2pd ${I2PD_VERSION} for windows-${ARCH} (MSYS2 ${MSYSTEM})"

pacman -S --noconfirm --needed \
  git \
  "${prefix}-gcc" \
  "${prefix}-cmake" \
  "${prefix}-make" \
  "${prefix}-boost" \
  "${prefix}-openssl" \
  "${prefix}-zlib" \
  gnupg

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

# Keep the verified upstream tree byte-compatible with our LF patch. MSYS2 may
# otherwise inherit core.autocrlf=true and make exact patch application fail.
git -c core.autocrlf=false clone "$I2PD_REPO" "$WORK/i2pd"
cd "$WORK/i2pd"
git checkout "tags/${I2PD_VERSION}"

if [ "$SKIP_GPG" = "1" ]; then
  echo "!! WARNING: SKIP_GPG=1 — NOT verifying the i2pd source signature."
else
  curl -fsSL "$R4SAS_KEY_URL" -o "$WORK/r4sas.gpg"
  "$REPO_ROOT/scripts/verify-upstream-tag.sh" "$I2PD_VERSION" "$WORK/r4sas.gpg"
fi

"${REPO_ROOT}/scripts/apply-upstream-patches.sh" "$WORK/i2pd"

# Exercise exact byte boundaries with the same MinGW runtime as this build.
g++ -std=c++20 -static -Ilibi2pd "$REPO_ROOT/scripts/test-log-bytes.cpp" \
  libi2pd/Log.cpp -lws2_32 -lmswsock -o "$WORK/test-log-bytes.exe"
( cd "$WORK" && ./test-log-bytes.exe )

cd build
cmake -G "MinGW Makefiles" -DWITH_STATIC=ON -DWITH_UPNP=OFF .
mingw32-make -j"$(nproc)"
strip i2pd.exe

cp i2pd.exe "$OUTDIR/i2pd.exe"
( cd "$OUTDIR" && sha256sum i2pd.exe > i2pd.exe.sha256 )

echo ">> Done:"; file "$OUTDIR/i2pd.exe"; cat "$OUTDIR/i2pd.exe.sha256"

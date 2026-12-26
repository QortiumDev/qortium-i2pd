#!/usr/bin/env bash
# Native Intel Mac dependencies. Use a new job-local directory and native tools.
# Set I2PD_DEPS_CACHE to a directory of source archives for an offline check.
set -euo pipefail

root=${1:?pass a new absolute work directory}
jobs=${2:?pass the build job count}
[[ "$root" = /* && "$jobs" =~ ^[1-9][0-9]*$ ]] || exit 2
mkdir "$root"
prefix="$root/prefix"
cd "$root"

fetch() {
  local url="$1" expected="$2" archive="${1##*/}"
  if [[ -n "${I2PD_DEPS_CACHE:-}" ]]; then
    cp "$I2PD_DEPS_CACHE/$archive" "$archive"
  else
    curl --proto '=https' -fsSL --connect-timeout 20 --max-time 240 --retry 2 -o "$archive" "$url"
  fi
  echo "$expected  $archive" | shasum -a 256 -c -
}

# Check every input before extracting or running any dependency source.
# Boost matches contrib/static/build-macos.sh in the verified 3.0.0 source.
boost="boost-1.92.0"
openssl="openssl-3.5.10"
zlib="zlib-1.4"
fetch "https://github.com/boostorg/boost/releases/download/$boost/$boost-b2-nodocs.tar.xz" \
  ea7b982002cc9dfbe59b0b217b206f470dc75f3de0bb2973d844118934d82411
fetch "https://github.com/openssl/openssl/releases/download/$openssl/$openssl.tar.gz" \
  809c73022dfbda5dc7c6c6908cb838d59cbbace61c02f4e6b5cbf0b3c456ca03
fetch "https://zlib.net/$zlib.tar.gz" \
  02dd159783677a749c04adbdd02b55b8a2bcc7e054f51b76b549199a916ad584

tar xzf "$zlib.tar.gz"
tar xzf "$openssl.tar.gz"
tar xJf "$boost-b2-nodocs.tar.xz"
(
  cd "$zlib"
  ./configure --static --prefix="$prefix"
  make -j"$jobs" libz.a
  make install
)
(
  cd "$openssl"
  # Configure selects the native target. Match i2pd's standalone Mac build.
  ./Configure --prefix="$prefix" --libdir=lib --openssldir=/nonexistent \
    no-autoload-config no-shared no-module no-dso no-engine no-tests no-docs
  make -j"$jobs" build_libs
  make install_dev
)
(
  cd "$boost"
  ./bootstrap.sh
  ./b2 -j"$jobs" --prefix="$prefix" --layout=system \
    --with-atomic --with-filesystem --with-program_options --with-container --with-json --with-url \
    cxxstd=20 link=static threading=multi variant=release install
)
for lib in z ssl crypto boost_atomic boost_filesystem boost_program_options boost_json boost_url boost_container; do
  archive="$prefix/lib/lib$lib.a"
  test -s "$archive" || { echo "Missing archive $archive" >&2; exit 1; }
  if [[ "$(uname -s)" == Darwin ]]; then
    lipo "$archive" -verify_arch "$(uname -m)"
  fi
done

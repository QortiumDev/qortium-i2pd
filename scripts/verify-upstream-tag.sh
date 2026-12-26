#!/bin/sh
# Run from the clean upstream checkout before applying downstream patches.
set -eu

version="${1:?usage: verify-upstream-tag.sh <version> <public-key>}"
key="${2:?missing public key}"
fingerprint=951928BB317024EFD053D73C66F6C87B98EBCFE2
tag="refs/tags/$version"

# Keep developer keyrings out of the build. A downloaded key file alone is
# not proof that the tag was signed by the expected maintainer.
GNUPGHOME="$(mktemp -d)"
export GNUPGHOME
trap 'rm -rf "$GNUPGHOME"' EXIT
gpg --batch --import "$key"
if ! git verify-tag --raw "$tag" 2>"$GNUPGHOME/status"; then
  cat "$GNUPGHOME/status" >&2
  exit 1
fi
# VALIDSIG includes the primary fingerprint last for a signing subkey.
if ! awk -v fp="$fingerprint" '
  $1 == "[GNUPG:]" && $2 == "VALIDSIG" && ($3 == fp || $NF == fp) { valid=1 }
  END { exit !valid }
' "$GNUPGHOME/status"; then
  echo "Unexpected signing key for i2pd $version" >&2
  exit 1
fi
head="$(git rev-parse HEAD)"
expected="$(git rev-parse "$tag^{commit}")"
changes="$(git status --porcelain)"
if [ "$head" != "$expected" ] || [ -n "$changes" ]; then
  echo "i2pd checkout does not match the verified tag" >&2
  exit 1
fi
echo "Verified i2pd $version against $fingerprint"

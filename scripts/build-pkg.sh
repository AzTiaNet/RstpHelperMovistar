#!/bin/sh
#
# Construye el paquete os-rtsphelper y un repositorio pkg listo para publicar.
# Debe ejecutarse en FreeBSD (lo hace la CI en una VM). Uso:
#
#   sh scripts/build-pkg.sh [directorio_salida]
#
# Variables opcionales:
#   PKG_SIGNING_KEY  ruta a una clave RSA privada para firmar el repositorio
#
set -eu

ROOT=$(cd "$(dirname "$0")/.." && pwd)
OUT=${1:-${ROOT}/dist}
WORK=$(mktemp -d)
STAGE=${WORK}/stage
LOCALBASE=/usr/local

mkvar() { awk -v k="$1" '$1 == k"=" { $1 = ""; sub(/^[ \t]+/, ""); print }' "${ROOT}/Makefile"; }

NAME=$(mkvar PLUGIN_NAME)
VERSION=$(mkvar PLUGIN_VERSION)
REVISION=$(mkvar PLUGIN_REVISION)
COMMENT=$(mkvar PLUGIN_COMMENT)
MAINTAINER=$(mkvar PLUGIN_MAINTAINER)
WWW=$(mkvar PLUGIN_WWW)
PKGNAME="os-${NAME}"
PKGVERSION=${VERSION}
if [ -n "${REVISION}" ] && [ "${REVISION}" != "0" ]; then
	PKGVERSION="${VERSION}_${REVISION}"
fi
HASH=$(git -C "${ROOT}" rev-parse --short=9 HEAD 2>/dev/null || echo unknown)

echo ">>> ${PKGNAME}-${PKGVERSION} (${HASH})"

# 1. árbol de instalación
mkdir -p "${STAGE}${LOCALBASE}"
(cd "${ROOT}/src" && find . -type f ! -name '*.pyc' ! -path '*/__pycache__/*' | tar -cf - -T -) | \
    tar -C "${STAGE}${LOCALBASE}" -xf -

mkdir -p "${STAGE}${LOCALBASE}/opnsense/version"
cat > "${STAGE}${LOCALBASE}/opnsense/version/${NAME}" <<EOT
{
    "product_abi": "",
    "product_arch": "",
    "product_conflicts": "",
    "product_email": "${MAINTAINER}",
    "product_hash": "${HASH}",
    "product_id": "${PKGNAME}",
    "product_name": "${NAME}",
    "product_tier": "4",
    "product_tree": "",
    "product_version": "${PKGVERSION}",
    "product_website": "${WWW}"
}
EOT

# 2. lista de ficheros
PLIST=${WORK}/plist
(cd "${STAGE}" && find . -type f | sed 's#^\.##' | sort) > "${PLIST}"

# 3. manifiesto
json_escape() { python3 -c 'import json,sys; print(json.dumps(sys.stdin.read()))'; }
DESC=$(json_escape < "${ROOT}/pkg-descr")
POSTI=$(json_escape < "${ROOT}/pkg/post-install.sh")
PRED=$(json_escape < "${ROOT}/pkg/pre-deinstall.sh")
POSTD=$(json_escape < "${ROOT}/pkg/post-deinstall.sh")

cat > "${WORK}/+MANIFEST" <<EOT
name: "${PKGNAME}"
version: "${PKGVERSION}"
origin: "opnsense/${PKGNAME}"
comment: "${COMMENT}"
maintainer: "${MAINTAINER}"
www: "${WWW}"
prefix: "${LOCALBASE}"
categories: [ "net" ]
licenselogic: "single"
licenses: [ "BSD2CLAUSE" ]
arch: "freebsd:*:*"
abi: "FreeBSD:*:*"
desc: ${DESC}
annotations: { product_hash: "${HASH}" }
scripts: {
  post-install: ${POSTI},
  pre-deinstall: ${PRED},
  post-deinstall: ${POSTD}
}
EOT

# 4. paquete + repositorio
mkdir -p "${OUT}/All"
pkg create -M "${WORK}/+MANIFEST" -r "${STAGE}" -p "${PLIST}" -o "${OUT}/All"
if [ -n "${PKG_SIGNING_KEY:-}" ]; then
	pkg repo "${OUT}" "${PKG_SIGNING_KEY}"
else
	pkg repo "${OUT}"
fi

rm -rf "${WORK}"
ls -l "${OUT}" "${OUT}/All"

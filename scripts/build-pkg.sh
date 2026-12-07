#!/bin/sh
#
# Build the os-rtsphelper package and a pkg repository ready to publish.
# Must run on FreeBSD (CI does it in a VM). Usage:
#
#   sh scripts/build-pkg.sh [output_directory]
#
# Optional variables:
#   PKG_SIGNING_KEY  path to an RSA private key used to sign the repository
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

# 1. install tree
mkdir -p "${STAGE}${LOCALBASE}"
(cd "${ROOT}/src" && find . -type f ! -name '*.pyc' ! -path '*/__pycache__/*' | tar -cf - -T -) | \
    tar -C "${STAGE}${LOCALBASE}" -xf -

# translations shipped with the plugin (see docs/UPSTREAM.md)
for PO in "${ROOT}"/lang/*.po; do
	[ -f "${PO}" ] || continue
	LC=$(basename "${PO}" .po)
	python3 "${ROOT}/scripts/i18n.py" compile "${PO}" \
	    "${STAGE}${LOCALBASE}/share/locale/${LC}/LC_MESSAGES/os-rtsphelper.mo"
done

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

# 2. file list
PLIST=${WORK}/plist
(cd "${STAGE}" && find . -type f | sed 's#^\.##' | sort) > "${PLIST}"

# 3. package scripts: the same steps opnsense/plugins (Mk/plugins.mk) adds
#    automatically, the plugin's own +*.pre/+*.post files and, only for this
#    self-hosted repository, plugin registration and GUI cache cleanup.
SCRIPTS=${WORK}/scripts
mkdir -p "${SCRIPTS}"
{
	[ -f "${ROOT}/+POST_INSTALL.pre" ] && cat "${ROOT}/+POST_INSTALL.pre"
	echo 'if [ -f /usr/local/etc/rc.d/configd ]; then /usr/local/etc/rc.d/configd restart; fi'
	for MODEL in $(cd "${ROOT}/src/opnsense/mvc/app/models" && find . -mindepth 2 -maxdepth 2 -type d | sed 's#^\./##' | sort); do
		echo "if [ -f /usr/local/opnsense/mvc/script/run_migrations.php ]; then /usr/local/opnsense/mvc/script/run_migrations.php ${MODEL}; fi"
	done
	echo 'if [ -f /usr/local/etc/rc.configure_plugins ]; then echo "Reloading plugin configuration"; /usr/local/etc/rc.configure_plugins POST_INSTALL; fi'
	for TPL in $(cd "${ROOT}/src/opnsense/service/templates" && find . -mindepth 2 -maxdepth 2 -type d | sed 's#^\./##' | sort); do
		echo "if [ -f /usr/local/sbin/configctl ]; then echo -n \"Reloading template ${TPL}: \"; /usr/local/sbin/configctl template reload ${TPL}; fi"
	done
	echo "if [ -x /usr/local/opnsense/scripts/firmware/register.php ]; then /usr/local/opnsense/scripts/firmware/register.php install ${PKGNAME}; fi"
	echo 'rm -f /tmp/opnsense_menu_cache.xml /tmp/opnsense_acl_cache.json'
	[ -f "${ROOT}/+POST_INSTALL.post" ] && cat "${ROOT}/+POST_INSTALL.post"
} > "${SCRIPTS}/post-install"
{
	[ -f "${ROOT}/+PRE_DEINSTALL.pre" ] && cat "${ROOT}/+PRE_DEINSTALL.pre"
	[ -f "${ROOT}/+PRE_DEINSTALL.post" ] && cat "${ROOT}/+PRE_DEINSTALL.post"
	true
} > "${SCRIPTS}/pre-deinstall"
{
	[ -f "${ROOT}/+POST_DEINSTALL.pre" ] && cat "${ROOT}/+POST_DEINSTALL.pre"
	echo "if [ -x /usr/local/opnsense/scripts/firmware/register.php ]; then /usr/local/opnsense/scripts/firmware/register.php remove ${PKGNAME}; fi"
	echo 'rm -f /tmp/opnsense_menu_cache.xml /tmp/opnsense_acl_cache.json'
	echo 'if [ -f /usr/local/etc/rc.d/configd ]; then /usr/local/etc/rc.d/configd restart; fi'
	echo 'if [ -f /usr/local/etc/rc.configure_plugins ]; then echo "Reloading plugin configuration"; /usr/local/etc/rc.configure_plugins POST_DEINSTALL; fi'
	[ -f "${ROOT}/+POST_DEINSTALL.post" ] && cat "${ROOT}/+POST_DEINSTALL.post"
	true
} > "${SCRIPTS}/post-deinstall"
for S in post-install pre-deinstall post-deinstall; do
	sh -n "${SCRIPTS}/${S}"
done

# 4. manifest
json_escape() { python3 -c 'import json,sys; print(json.dumps(sys.stdin.read()))'; }
DESC=$(json_escape < "${ROOT}/pkg-descr")
POSTI=$(json_escape < "${SCRIPTS}/post-install")
PRED=$(json_escape < "${SCRIPTS}/pre-deinstall")
POSTD=$(json_escape < "${SCRIPTS}/post-deinstall")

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

# 5. package + repository
mkdir -p "${OUT}/All"
pkg create -M "${WORK}/+MANIFEST" -r "${STAGE}" -p "${PLIST}" -o "${OUT}/All"
if [ -n "${PKG_SIGNING_KEY:-}" ]; then
	pkg repo "${OUT}" "${PKG_SIGNING_KEY}"
else
	pkg repo "${OUT}"
fi

rm -rf "${WORK}"
ls -l "${OUT}" "${OUT}/All"

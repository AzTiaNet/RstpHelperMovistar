PLUGIN_NAME=		rtsphelper
PLUGIN_VERSION=		1.1.0
PLUGIN_REVISION=	0
PLUGIN_COMMENT=		RTSP proxy that opens the RTP ports requested by IPTV clients
PLUGIN_MAINTAINER=	AzTiaNet
PLUGIN_WWW=		https://github.com/AzTiaNet/RstpHelperMovistar
PLUGIN_NO_ABI=		yes

# Ready for the opnsense/plugins tree (copy to net/rtsphelper, see
# docs/UPSTREAM.md). The self-hosted repository uses scripts/build-pkg.sh.
.include "../../Mk/plugins.mk"

################################################################################
# SPDX-License-Identifier: GPL-3.0-only
################################################################################
SIS_GRAPH_VERSION = 0.1.0-alpha.5
SIS_GRAPH_SITE = $(BR2_EXTERNAL_COMOS_W_PATH)/graph
SIS_GRAPH_SITE_METHOD = local
SIS_GRAPH_LICENSE = GPL-3.0-only
SIS_GRAPH_LICENSE_FILES = COPYING
SIS_GRAPH_DEPENDENCIES = host-pkgconf host-wayland wayland wayland-protocols libxkbcommon harfbuzz python3 comos-pkg comos-cdk
SIS_GRAPH_CONF_OPTS = -DBUILD_TESTING=OFF -DSIS_GRAPH_CXX26=OFF \
	-DSIS_GRAPH_TYPOGRAPHY=ON -DSIS_GRAPH_WAYLAND=ON \
	-DSIS_GRAPH_X11=OFF -DSIS_GRAPH_NATIVE_SEAT=ON \
	-DWAYLAND_SCANNER=$(HOST_DIR)/bin/wayland-scanner \
	-DWAYLAND_PROTOCOL_DIR=$(STAGING_DIR)/usr/share/wayland-protocols

define SIS_GRAPH_INSTALL_BACKEND
	$(INSTALL) -d $(TARGET_DIR)/usr/lib/comos-w
	$(INSTALL) -m 0644 $(BR2_EXTERNAL_COMOS_W_PATH)/workstation/comos_w.py $(BR2_EXTERNAL_COMOS_W_PATH)/workstation/text_workspace.py $(BR2_EXTERNAL_COMOS_W_PATH)/workstation/native_bridge.py $(TARGET_DIR)/usr/lib/comos-w/
	$(INSTALL) -D -m 0644 $(BR2_EXTERNAL_COMOS_W_PATH)/examples/node-synthetic.json $(TARGET_DIR)/usr/share/comos-w/node-synthetic.json
endef
SIS_GRAPH_POST_INSTALL_TARGET_HOOKS += SIS_GRAPH_INSTALL_BACKEND
$(eval $(cmake-package))

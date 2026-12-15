################################################################################
# SPDX-License-Identifier: GPL-3.0-only
################################################################################
COMOS_W_UI_VERSION = 0.1.0-alpha.3-w-native
COMOS_W_UI_SITE = $(BR2_EXTERNAL_COMOS_W_PATH)/native
COMOS_W_UI_SITE_METHOD = local
COMOS_W_UI_LICENSE = GPL-3.0-only
COMOS_W_UI_LICENSE_FILES = COPYING
COMOS_W_UI_DEPENDENCIES = qt6base python3 comos-pkg
COMOS_W_UI_INSTALL_STAGING = NO

define COMOS_W_UI_INSTALL_BACKEND
	$(INSTALL) -d $(TARGET_DIR)/usr/lib/comos-w
	$(INSTALL) -m 0644 $(BR2_EXTERNAL_COMOS_W_PATH)/workstation/comos_w.py $(BR2_EXTERNAL_COMOS_W_PATH)/workstation/text_workspace.py $(BR2_EXTERNAL_COMOS_W_PATH)/workstation/dev_workspace.py $(BR2_EXTERNAL_COMOS_W_PATH)/workstation/native_bridge.py $(TARGET_DIR)/usr/lib/comos-w/
	$(INSTALL) -D -m 0644 $(BR2_EXTERNAL_COMOS_W_PATH)/examples/node-synthetic.json $(TARGET_DIR)/usr/share/comos-w/node-synthetic.json
endef
COMOS_W_UI_POST_INSTALL_TARGET_HOOKS += COMOS_W_UI_INSTALL_BACKEND

$(eval $(cmake-package))

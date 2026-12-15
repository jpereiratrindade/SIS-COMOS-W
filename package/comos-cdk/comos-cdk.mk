################################################################################
# SPDX-License-Identifier: GPL-3.0-only
################################################################################
COMOS_CDK_VERSION = 0.1.0-dev
COMOS_CDK_SITE = $(BR2_EXTERNAL_COMOS_W_PATH)/tools
COMOS_CDK_SITE_METHOD = local
COMOS_CDK_LICENSE = GPL-3.0-only
COMOS_CDK_LICENSE_FILES = ../COPYING
COMOS_CDK_DEPENDENCIES = python3

define COMOS_CDK_INSTALL_TARGET_CMDS
	$(INSTALL) -D -m 0755 $(BR2_EXTERNAL_COMOS_W_PATH)/tools/comos-cdk $(TARGET_DIR)/usr/bin/comos-cdk
	$(INSTALL) -D -m 0644 $(BR2_EXTERNAL_COMOS_W_PATH)/workstation/dev_workspace.py $(TARGET_DIR)/usr/lib/comos-w/dev_workspace.py
endef

$(eval $(generic-package))


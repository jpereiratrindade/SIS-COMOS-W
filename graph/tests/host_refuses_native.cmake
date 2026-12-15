# SPDX-License-Identifier: GPL-3.0-only
execute_process(COMMAND "${CLIENT}" --comos-seat RESULT_VARIABLE code ERROR_VARIABLE err TIMEOUT 5)
if(NOT "${code}" STREQUAL "2" OR NOT err MATCHES "COMOS seat contract disabled in host build")
  message(FATAL_ERROR "Host failed to reject native seat option: ${code}: ${err}")
endif()

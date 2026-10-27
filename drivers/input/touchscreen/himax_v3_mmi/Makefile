# SPDX-License-Identifier: GPL-2.0
obj-$(CONFIG_INPUT_HIMAX_V3_MMI) += himax_v3_mmi.o

ccflags-y += -D__HIMAX_PLATFORM_SPI__ \
             -DCONFIG_TOUCHSCREEN_HIMAX_DEBUG \
             -DCONFIG_TOUCHSCREEN_HIMAX_INSPECT

# CONFIG_HMX_DB enables the upstream/dev-board regulator path (regulator_get "vdd"/"avdd")
# which the TB128FU (lenovo,tb128 / khaje-idp reference) does NOT provide: the panel is
# "no_labibb" and the touch relies on always-on rails. Match the factory kernel and use
# the gpio-only power path (himax,rst-gpio / himax,irq-gpio) instead.

ccflags-$(CONFIG_TOUCHSCREEN_HIMAX_V3_MMI_INCELL) += -DCONFIG_TOUCHSCREEN_HIMAX_INCELL

ccflags-$(CONFIG_INPUT_HIMAX_V3_MMI_IC_HX83102D) += -D__HIMAX_HX83102D_MOD__ \
                                                    -DHX_CODE_OVERLAY

# Double-tap gesture depends on the vendor sensors class (linux/sensors.h),
# which does not exist in mainline; keep the Kconfig option disabled until
# gesture support is reworked on top of mainline wakeup sources.
#ccflags-$(CONFIG_INPUT_HIMAX_V3_MMI_ENABLE_DOUBLE_TAP) += -DHIMAX_V2_SENSOR_EN

ccflags-$(CONFIG_INPUT_TOUCHSCREEN_HIMAX_V3_MMI_0FLASH) += -DHX_ZERO_FLASH

himax_v3_mmi-objs := support_ic/himax_v3_mmi_hx83102d/himax_ic_HX83102d.o \
                     himax_common.o \
                     himax_debug.o \
                     himax_ic_incell_core.o \
                     himax_inspection.o \
                     himax_platform_QCT_SPI.o

ccflags-y += -I$(srctree)/drivers/input/touchscreen/himax_v3_mmi \
             -I$(srctree)/drivers/input/touchscreen/himax_v3_mmi/support_ic \
             -I$(srctree)/drivers/input/touchscreen/himax_v3_mmi/support_ic/himax_v3_mmi_hx83102d

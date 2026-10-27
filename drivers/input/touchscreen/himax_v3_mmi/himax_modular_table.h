/* SPDX-License-Identifier: GPL-2.0 */
/*  Himax Android Driver Sample Code for modularize functions
 *
 *  Copyright (C) 2019 Himax Corporation.
 *
 *  This software is licensed under the terms of the GNU General Public
 *  License version 2,  as published by the Free Software Foundation,  and
 *  may be copied,  distributed,  and modified under those terms.
 *
 *  This program is distributed in the hope that it will be useful,
 *   but WITHOUT ANY WARRANTY; without even the implied warranty of
 *  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 *  GNU General Public License for more details.
 */

#ifndef __HIMAX_MODULAR_TABLE_H__
#define __HIMAX_MODULAR_TABLE_H__

#include "himax_ic_core.h"

#define TO_STR(VAR)	#VAR
#define DECLARE(sym)	struct himax_chip_entry sym; \
			EXPORT_SYMBOL(sym)

/*
 * Mainline port: kallsyms_lookup_name() is no longer exported, so the
 * IC chip entry is referenced directly. Both the core and the HX83102D
 * IC code are linked into the same module.
 */
extern struct himax_chip_entry HX_MOD_KSYM_HX83102;

static struct himax_chip_entry *get_chip_entry_by_index(int32_t idx)
{
	return &HX_MOD_KSYM_HX83102;
}

enum modular_table {
	MODULE_NOT_FOUND = -1,
	MODULE_FOUND,
	MODULE_EMPTY,
};

/*
 * Return 1 when specified entry is empty, 0 when not, -1 when index error
 */
static int32_t isEmpty(int32_t idx)
{
	struct himax_chip_entry *entry;

	if (idx < 0)
		return MODULE_NOT_FOUND;

	entry = get_chip_entry_by_index(idx);
	if (entry)
		return (entry->core_chip_dt == NULL)?MODULE_EMPTY:MODULE_FOUND;

	return MODULE_NOT_FOUND;
}

/*
 * Search for created entry, if not existed, return 1st
 * Return index of himax_ksym_lookup
 */
static int32_t himax_get_ksym_idx(void)
{
	if (isEmpty(0) == MODULE_FOUND)
		return 0;

	if (isEmpty(0) == MODULE_EMPTY)
		return 0;

	/*incorrect use state, means no ic defined*/
	return MODULE_NOT_FOUND;
}

#endif

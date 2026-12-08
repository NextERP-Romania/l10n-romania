# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).


def pre_init_hook(env):
    """Keep the existing hourly cost: it becomes the operating cost, so the
    computed total stays the same after install. The columns are created
    before the module loads, so no recompute can reset the hourly cost."""
    env.cr.execute(
        """
        ALTER TABLE mrp_workcenter
            ADD COLUMN IF NOT EXISTS l10n_ro_operating_cost_hour double precision,
            ADD COLUMN IF NOT EXISTS l10n_ro_overhead_cost_hour double precision;
        UPDATE mrp_workcenter
           SET l10n_ro_operating_cost_hour = COALESCE(costs_hour, 0),
               l10n_ro_overhead_cost_hour = 0;
        """
    )

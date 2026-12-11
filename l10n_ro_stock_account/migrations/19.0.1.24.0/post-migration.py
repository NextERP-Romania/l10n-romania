from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """The moves in another unit than their product's, left by the
    pre-migration: their quantity has to be converted."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    cr.execute(
        """
        SELECT sm.id
          FROM stock_move sm
          JOIN product_product pp ON pp.id = sm.product_id
          JOIN product_template pt ON pt.id = pp.product_tmpl_id
         WHERE pt.uom_id != sm.product_uom
           AND sm.quantity != 0
           AND sm.value IS NOT NULL
        """
    )
    ids = [row[0] for row in cr.fetchall()]
    if ids:
        env["stock.move"].browse(ids)._compute_l10n_ro_unit_value()

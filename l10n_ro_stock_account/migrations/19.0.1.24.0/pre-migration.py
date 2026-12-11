from odoo.tools.sql import column_exists, create_column


def migrate(cr, version):
    """Fill the unit value of the moves in SQL: computed by the ORM on install
    it would read every move of the database one by one. Only the moves in the
    unit of their product are filled here; the others are left to the
    post-migration, which converts the quantity."""
    if column_exists(cr, "stock_move", "l10n_ro_unit_value"):
        return
    create_column(cr, "stock_move", "l10n_ro_unit_value", "numeric")
    cr.execute(
        """
        UPDATE stock_move sm
           SET l10n_ro_unit_value = abs(sm.value) / sm.quantity
          FROM product_product pp
          JOIN product_template pt ON pt.id = pp.product_tmpl_id
         WHERE pp.id = sm.product_id
           AND pt.uom_id = sm.product_uom
           AND sm.quantity != 0
           AND sm.value IS NOT NULL
        """
    )

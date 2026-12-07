from odoo import models


class MbaIntercompanyHelper(models.AbstractModel):
    _name = 'mba.intercompany.helper'
    _description = 'Inter-Company Flow Helpers'

    def _mba_company_from_partner(self, partner):
        """Return the company whose partner is ``partner`` or one of its parents.

        The ``parent_of`` lookup makes child contacts of a company partner
        resolve to that company, so a vendor or customer set as an address of
        the company still triggers the inter-company flow.
        """
        if not partner:
            return self.env['res.company']
        return self.env['res.company'].sudo().search(
            [('partner_id', 'parent_of', partner.id)], limit=1
        )

    def _mba_analytic_distribution(self, source_distribution, source_accounts,
                                   product, partner, company):
        """Return the analytic distribution to use on the mirror document.

        Defaults of the target company distribution models are merged with the
        distribution of the source document. Accounts bound to another company
        are dropped: an analytic account of one company is not valid on the
        documents of another one.
        """
        if 'account.analytic.distribution.model' not in self.env:
            return {}
        distribution = self.env['account.analytic.distribution.model']._get_distribution({
            'product_id': product.id,
            'product_categ_id': product.categ_id.id,
            'partner_id': partner.id,
            'partner_category_id': partner.category_id.ids,
            'company_id': company.id,
        }) or {}
        if not source_distribution:
            return distribution

        foreign_accounts = set(source_accounts.filtered('company_id').ids)
        for key, value in source_distribution.items():
            if key == '__update__':
                continue
            parts = key.split(',')
            if not all(part.isdigit() for part in parts):
                continue
            if foreign_accounts.intersection(int(part) for part in parts):
                continue
            distribution[key] = value
        return distribution

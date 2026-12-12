from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class AccountMove(models.Model):
    _inherit = 'account.move'

    collaborator_ids = fields.One2many(
        'account.move.collaborator',
        'move_id',
        string='Collaborators',
    )
    collaborator_unassigned = fields.Monetary(
        string='Unassigned amount',
        compute='_compute_collaborator_unassigned',
        currency_field='currency_id',
        help='Invoice total minus the amounts already assigned to collaborators.',
    )

    @api.depends('amount_total', 'collaborator_ids.amount')
    def _compute_collaborator_unassigned(self):
        for move in self:
            if move.collaborator_ids:
                assigned = sum(move.collaborator_ids.mapped('amount'))
                move.collaborator_unassigned = move.currency_id.round(move.amount_total - assigned)
            else:
                move.collaborator_unassigned = 0.0

    def action_split_collaborators_equally(self):
        """Give every collaborator the same share of the invoice total.
        Shares are rounded to the currency; the last collaborator takes the rounding difference,
        so the shares always add up to the total (e.g. 100.00 between 3 people: 33.33, 33.33, 33.34)."""
        for move in self:
            if move.state != 'draft':
                raise UserError(_("You can only split the amounts of a draft invoice."))
            collaborators = move.collaborator_ids
            if not collaborators:
                raise UserError(_("Add at least one collaborator before splitting the invoice."))
            share = move.currency_id.round(move.amount_total / len(collaborators))
            for col in collaborators[:-1]:
                col.amount = share
            collaborators[-1].amount = move.currency_id.round(move.amount_total - share * (len(collaborators) - 1))
        return True

    @api.constrains('state', 'collaborator_ids')
    def _check_collaborative_amounts(self):
        for move in self:
            if move.state == 'posted' and move.move_type in ('out_invoice', 'out_refund') and move.collaborator_ids:
                total_share = sum(move.collaborator_ids.mapped('amount'))
                if move.currency_id.compare_amounts(total_share, move.amount_total) != 0:
                    symbol = move.currency_id.symbol or ''
                    raise ValidationError(_(
                        "The sum of the assigned amounts (%(total_share).2f %(symbol)s) must equal the invoice total (%(amount_total).2f %(symbol)s)."
                    ) % {
                        'total_share': total_share,
                        'amount_total': move.amount_total,
                        'symbol': symbol,
                    })

# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simone.orsi@camptocamp.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
from unittest.mock import patch

from odoo_test_helper import FakeModelLoader

from odoo.fields import Command
from odoo.tests import TransactionCase


class TestLineNumbering(TransactionCase):
    @classmethod
    def setUpClass(cls):
        """Load the fake order and line models."""
        super().setUpClass()
        cls.loader = FakeModelLoader(cls.env, cls.__module__)
        cls.loader.backup_registry()
        from .fake_models import LineNumberingTestLine, LineNumberingTestOrder

        cls.loader.update_registry((LineNumberingTestOrder, LineNumberingTestLine))
        cls.addClassCleanup(cls.loader.restore_registry)
        cls.order_model = cls.env["line.numbering.test.order"]

    def _create_order(self, *names, **kw):
        """Create an order with one line per name."""
        return self.order_model.create(
            {
                "name": "Test",
                "line_ids": [Command.create({"name": name}) for name in names],
                **kw,
            }
        )

    def _positions(self, order):
        """Positions of the order's lines, in their order."""
        return order.line_ids.mapped("position")

    def test_create_numbers_lines(self):
        """Lines get positions 1, 2, 3 when the order is created."""
        order = self._create_order("A", "B", "C")
        self.assertEqual(self._positions(order), [1, 2, 3])

    def test_write_add_line_renumbers(self):
        """A line added through the lines field is numbered after the others."""
        order = self._create_order("A")
        order.write({"line_ids": [Command.create({"name": "B"})]})
        self.assertEqual(self._positions(order), [1, 2])

    def test_write_remove_line_renumbers(self):
        """Removing a line closes the gap in the positions."""
        order = self._create_order("A", "B", "C")
        order.write({"line_ids": [Command.delete(order.line_ids[0].id)]})
        self.assertEqual(self._positions(order), [1, 2])

    def test_positions_follow_line_order(self):
        """Positions follow the lines' model order, not their creation order."""
        order = self._create_order("A", "B")
        line_a, line_b = order.line_ids
        line_b.sequence = 1
        order.renumber_lines_positions()
        self.assertEqual(line_b.position, 1)
        self.assertEqual(line_a.position, 2)

    def test_write_other_field_does_not_renumber(self):
        """Writing a field other than the lines leaves positions untouched."""
        order = self._create_order("A", "B")
        order.line_ids[0].position = 99
        order.write({"name": "Renamed"})
        self.assertEqual(self._positions(order), [99, 2])

    def test_skip_context_key(self):
        """The skip context key disables only the automatic numbering."""
        order = self._create_order("A", "B").with_context(skip_line_auto_renumber=True)
        order.write({"line_ids": [Command.create({"name": "C"})]})
        self.assertEqual(self._positions(order), [1, 2, 0])
        order.renumber_lines_positions()
        self.assertEqual(self._positions(order), [1, 2, 3])

    def test_step(self):
        """Positions are multiples of the numbering step."""
        with patch.object(type(self.order_model), "_line_numbering_step", 10):
            order = self._create_order("A", "B", "C")
        self.assertEqual(self._positions(order), [10, 20, 30])

    def test_char_position_field(self):
        """A char position field gets the positions as strings."""
        order_class = type(self.order_model)
        with (
            patch.object(
                order_class, "_line_numbering_position_field", "position_char"
            ),
            patch.object(order_class, "_line_numbering_step", 10),
        ):
            order = self._create_order("A", "B")
            line_a = order.line_ids[0]
            # Unchanged positions are not written again: the only query is the
            # one `sorted()` issues on 18.0 to order the lines (cached on 19.0).
            with self.assertQueryCount(1):
                order.renumber_lines_positions()
        self.assertEqual(order.line_ids.mapped("position_char"), ["10", "20"])
        self.assertEqual(line_a.position_char, "10")
        self.assertEqual(self._positions(order), [0, 0])

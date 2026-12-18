# Run without a database: python -m unittest autozonepro.autozonepro.doctype.packing_list.test_packing_list
import unittest
from unittest.mock import patch

import frappe

from autozonepro.autozonepro.doctype.packing_list.packing_list import PackingList


def item(qty, code="A", uom="Nos"):
    return frappe._dict(item=code, item_name=code, qty=qty, uom=uom)


def packed(qty, box=1, code="A", **kwargs):
    if isinstance(qty, int) and isinstance(box, int):
        kwargs.setdefault("custom_qr_codes", "\n".join(f"{ord(code[0])}{box}{i}" for i in range(qty)))
    return frappe._dict(item=code, quantity=qty, box_number=box, uom="Nos", **kwargs)


class TestPackingList(unittest.TestCase):
    def make_doc(self, items, boxes):
        # Exercise the real controller without requiring site metadata or DB writes.
        doc = PackingList.__new__(PackingList)
        doc.__dict__.update(table_ttya=items, table_hqkk=boxes)
        return doc

    def setUp(self):
        def throw(message, **kwargs):
            raise frappe.ValidationError(message)

        self.throw_patch = patch("frappe.throw", side_effect=throw)
        self.throw_patch.start()
        self.addCleanup(self.throw_patch.stop)

    def test_duplicate_lines_require_combined_quantity(self):
        doc = self.make_doc([item(5), item(5)], [packed(5)])
        doc.validate()  # Partial packing is a valid draft.
        missing = doc.get_missing_or_invalid_packed_items()
        self.assertEqual(missing[0]["required_qty"], 10)
        self.assertEqual(missing[0]["packed_qty"], 5)
        with self.assertRaises(frappe.ValidationError):
            doc.validate_packaging_complete()
        doc.table_hqkk.append(packed(5, box=2))
        doc.validate()
        doc.validate_packaging_complete()
        self.assertEqual(doc.total_qty, 10)
        self.assertEqual(doc.total_boxes, 2)

    def test_mixed_legacy_and_indexed_rows_are_counted(self):
        doc = self.make_doc([item(10)], [packed(4), packed(6, box=2, source_row_idx=0)])
        doc.validate()
        doc.validate_packaging_complete()
        doc.table_hqkk.append(packed(4, box=3))
        with self.assertRaises(frappe.ValidationError):
            doc.validate()

    def test_matching_index_cannot_substitute_the_wrong_item(self):
        doc = self.make_doc([item(10, code="B")], [packed(10, source_row_idx=0)])
        with self.assertRaises(frappe.ValidationError):
            doc.validate()

    def test_reordering_source_rows_does_not_change_packed_identity(self):
        doc = self.make_doc(
            [item(3, code="B"), item(5)],
            [packed(5, source_row_idx=0), packed(3, box=2, code="B", source_row_idx=1)],
        )
        doc.validate()
        doc.validate_packaging_complete()

    def test_same_item_in_different_uoms_is_not_combined(self):
        doc = self.make_doc([item(5), item(2, uom="Box")], [packed(7)])
        with self.assertRaises(frappe.ValidationError):
            doc.validate()
        doc.table_hqkk = [packed(5), frappe._dict(item="A", quantity=2, box_number=2, uom="Box", custom_qr_codes="11\n12")]
        doc.validate()
        doc.validate_packaging_complete()

    def test_extra_items_are_rejected_even_when_required_items_are_complete(self):
        doc = self.make_doc([item(5)], [packed(5), packed(1, box=2, code="EXTRA")])
        with self.assertRaises(frappe.ValidationError):
            doc.validate()

    def test_invalid_quantities_are_rejected(self):
        for qty in (0, -1, 1.5, float("inf"), float("nan")):
            with self.subTest(qty=qty):
                doc = self.make_doc([item(5)], [packed(qty)])
                with self.assertRaises(frappe.ValidationError):
                    doc.validate()

    def test_invalid_box_numbers_are_rejected(self):
        for box in (0, -1, 1.5):
            with self.subTest(box=box):
                doc = self.make_doc([item(5)], [packed(5, box=box)])
                with self.assertRaises(frappe.ValidationError):
                    doc.validate()

    def test_empty_draft_cannot_be_submitted(self):
        doc = self.make_doc([], [])
        doc.validate()
        with self.assertRaises(frappe.ValidationError):
            doc.validate_packaging_complete()

    def test_unit_numbers_preserve_zeros(self):
        doc = self.make_doc(
            [item(4)], [packed(3, custom_qr_codes="00017\n17\n18"), packed(1, box=2)]
        )
        doc.validate()
        doc.validate_packaging_complete()
        self.assertEqual(doc.table_hqkk[0].custom_qr_codes, "00017\n17\n18")
        self.assertEqual(doc.total_qty, 4)

    def test_seven_units_require_exactly_seven_codes(self):
        for count in (0, 6, 7, 8):
            with self.subTest(count=count):
                codes = "\n".join(str(i) for i in range(count))
                doc = self.make_doc([item(7)], [packed(7, custom_qr_codes=codes)])
                if count == 7:
                    doc.validate()
                    doc.validate_packaging_complete()
                else:
                    with self.assertRaisesRegex(frappe.ValidationError, "requires 7 QR codes"):
                        doc.validate()

    def test_duplicate_unit_numbers_rejected_across_items_and_boxes(self):
        for rows in [
            [packed(2, custom_qr_codes="123\n123")],
            [packed(1, custom_qr_codes="123"), packed(1, box=2, custom_qr_codes="123")],
            [packed(1, custom_qr_codes="123"), packed(1, code="B", custom_qr_codes="123")],
        ]:
            with self.subTest(rows=rows):
                doc = self.make_doc([item(2), item(1, code="B")], rows)
                with self.assertRaisesRegex(frappe.ValidationError, "already packed"):
                    doc.validate()

    def test_text_codes_preserve_case_punctuation_and_spaces(self):
        codes = ["12A", "1.5", "-1", "12 34", "１２", "AZ-007/Blue#1", "az-007/Blue#1", "A&B"]
        labels = "\n".join(codes)
        doc = self.make_doc([item(len(codes))], [packed(len(codes), custom_qr_codes=labels)])
        doc.validate()
        self.assertEqual(doc.table_hqkk[0].custom_qr_codes, labels)

    def test_text_duplicates_ignore_surrounding_whitespace(self):
        doc = self.make_doc([item(2)], [packed(2, custom_qr_codes="AZ-01\n AZ-01 ")])
        with self.assertRaisesRegex(frappe.ValidationError, "already packed"):
            doc.validate()

    def test_blank_and_excess_codes_rejected(self):
        for codes in ["", "   ", "123\n456"]:
            with self.subTest(codes=codes):
                doc = self.make_doc([item(1)], [packed(1, custom_qr_codes=codes)])
                with self.assertRaises(frappe.ValidationError):
                    doc.validate()

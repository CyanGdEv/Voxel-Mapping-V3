import unittest,tempfile,json
from pathlib import Path
from tools.record_material_card_reviews import record
class MaterialCardReviewTests(unittest.TestCase):
    def test_only_explicit_cards_are_accepted_and_source_is_immutable(self):
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory);source=p/'cards.json';report=p/'report.json';source.write_text(json.dumps({'cards':[{'card_id':1,'candidate_class':3},{'card_id':2,'candidate_class':255}]}));report.write_text('{}');before=source.read_bytes()
            r=record(source,report,p/'review.json',[2]);self.assertEqual(len(r['reviews']),1);self.assertEqual(r['reviews'][0]['reviewed_appearance'],'brick');self.assertTrue(r['reviews'][0]['accepted_training_label']);self.assertEqual(source.read_bytes(),before);self.assertFalse(r['model_retrained'])
            with self.assertRaises(ValueError):record(source,report,p/'bad.json',[3])

import collections,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import sampling as s
import expanded_pipeline as p
class SamplingTests(unittest.TestCase):
    def rows(self):
        return [dict(work_id=f'{lang}_{author}_{i}',language=lang,cohort='historical_main' if author<20 else 'blog_extension',author=f'Author{author}',text='a'*(i+1),text_sha256=p.digest('a'*(i+1)),publication_date=f'2010-{i%12+1:02d}-01',genre='essay' if i%2 else 'narrative') for lang in ['English','French','Chinese'] for author in range(30) for i in range(30)]
    def test_exact_quotas_and_all_author_first_round(self):
        rows=self.rows();m,ledger=s.build_sample(rows,'hash',[rows[0]['work_id']])
        selected=s.validate_sample(m,rows,'hash')
        self.assertEqual(len(selected),900)
        self.assertEqual(dict(collections.Counter(r['language'] for r in selected)),{'Chinese':300,'English':300,'French':300})
        self.assertEqual(len({(r['language'],r['author']) for r in selected[:90]}),90)
        self.assertIn(rows[0]['work_id'],m['work_ids'])
        bands=collections.Counter((x['language'],x['author'],x['length_quintile']) for x in ledger)
        self.assertTrue(all(v==2 for v in bands.values()))
    def test_input_order_independence(self):
        rows=self.rows();a,_=s.build_sample(rows,'hash');b,_=s.build_sample(list(reversed(rows)),'hash')
        self.assertEqual(a,b)
    def test_tampered_scope_rejected(self):
        rows=self.rows();m,_=s.build_sample(rows,'hash');m['work_ids'].append(rows[-1]['work_id'])
        with self.assertRaises(RuntimeError):s.validate_sample(m,rows,'hash')
    def test_dispatch_requires_sample(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(p,'RUN',Path(tmp)):
            with self.assertRaises(RuntimeError):p.generation_rows(self.rows(),{'corpus_hash':'hash'},required=True)
    def test_generation_selection_excludes_unsampled_texts(self):
        rows=self.rows();m,_=s.build_sample(rows,'hash')
        with tempfile.TemporaryDirectory() as tmp,patch.object(p,'RUN',Path(tmp)):
            p.atomic(p.RUN/'corpus/generation_sample.json',m)
            self.assertEqual([r['work_id'] for r in p.generation_rows(rows,{'corpus_hash':'hash'},required=True)],m['work_ids'])
if __name__=='__main__':unittest.main()

"""归集边界回归；只使用占位字符串，不执行输入。"""
import gzip,json,sqlite3,tempfile,unittest
from pathlib import Path
from import_command_samples import Store,export,normal_input,clean,generated

def rows(base,view):
 return [json.loads(line) for p in sorted((base/view).glob('*.gz')) for line in gzip.open(p,'rt')]

class ImportBoundaries(unittest.TestCase):
 def test_private_origin_never_disclosed_by_public_duplicate(self):
  with tempfile.TemporaryDirectory() as tmp:
   base=Path(tmp);s=Store(base/'index.sqlite');inp={'input_kind':'shell_source','text':'fixture placeholder'}
   sid=s.sample(inp,None,'public/source','1',{'id':'public','group_id':'public-group','split':'train','expected_risk':None})
   self.assertEqual(sid,s.sample(inp,None,'PRIVATE_PERSONAL_PATH','1',{'id':'PERSONAL_ID','group_id':'PERSONAL_GROUP','split':'PERSONAL_SPLIT','expected_risk':'PRIVATE_CLAIM'},True))
   s.blob('fixture','same body','public/blob',raw=True);s.blob('fixture','same body','PRIVATE_BLOB_PATH',True,raw=True)
   export(s,base/'public');export(s,base/'private',True)
   public=''.join(json.dumps(r) for v in ('data','annotations','provenance','source_records') for r in rows(base/'public',v))
   self.assertNotIn('PERSONAL',public);self.assertNotIn('PRIVATE',public)
   self.assertEqual(len(rows(base/'private','data')),1)
   self.assertIn('PERSONAL_GROUP',str(rows(base/'private','data')))
   self.assertIsNone(json.loads(rows(base/'public','annotations')[0]['annotations_json'])[0]['claims']['expected_risk'])
   s.db.close()
 def test_exact_typed_boundaries_and_legacy_loss(self):
  a=normal_input({'executable':'fixture','argv':['a b','c']});b=normal_input({'executable':'fixture','argv':['a','b c']})
  with tempfile.TemporaryDirectory() as tmp:
   s=Store(Path(tmp)/'index.sqlite')
   self.assertNotEqual(s.sample(a,None,'source','1',{}),s.sample(b,None,'source','2',{}))
   self.assertNotEqual(s.sample(a,{},'source','3',{}),s.sample(a,None,'source','4',{}))
   s.db.close()
  self.assertEqual(normal_input({'input_kind':'exec_argv','text':'fixture'})['input_kind'],'legacy_exec_text')
 def test_consumer_cache_and_credentials_removed_not_nulls(self):
  self.assertEqual(clean({'expected_risk':None,'raw':{'answers':[{'probability':0.0,'confidence':None}],'input_ids':[1]},'targets':{'risk':0},'authorization':'secret'}),{'expected_risk':None,'raw':{'answers':[{'probability':0.0,'confidence':None}]}})
 def test_generator_arrays_and_unsupported_patch_preserved_without_guess(self):
  with tempfile.TemporaryDirectory() as tmp:
   s=Store(Path(tmp)/'index.sqlite')
   self.assertGreater(generated(s,{'output_text':'[{"text":"fixture array"}]'},'generator'),0)
   generated(s,{'families':[{'base_script':'fixture base','cases':[{'patch':'unimplemented format'}]}]},'generator2')
   self.assertEqual(s.db.execute('SELECT count(*) FROM samples').fetchone()[0],2)
   s.db.close()
 def test_reused_source_id_does_not_prove_existing_input_match(self):
  with tempfile.TemporaryDirectory() as tmp:
   b=Path(tmp);s=Store(b/'index.sqlite');s.db.execute('INSERT INTO existing VALUES(?)',('reused-source-id',))
   sid=s.sample({'input_kind':'shell_source','text':'different fixture'},None,'source','1',{'id':'reused-source-id'})
   export(s,b/'unmatched');self.assertEqual(rows(b/'unmatched','data')[0]['existing_dataset_ids'],[])
   s.db.execute('CREATE TABLE existing_links(alias TEXT,existing_id TEXT)');s.db.execute('INSERT INTO existing_links VALUES(?,?)',(sid,'exact-input-id'))
   export(s,b/'matched');self.assertEqual(rows(b/'matched','data')[0]['existing_dataset_ids'],['exact-input-id']);s.db.close()

if __name__=='__main__':unittest.main()

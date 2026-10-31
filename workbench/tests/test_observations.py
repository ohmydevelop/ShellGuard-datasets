"""本机来源隔离、隐私/保护项拒绝展示、机器答案不变金标和临时人工导出。"""
import gzip,hashlib,json,tempfile,unittest
from pathlib import Path
from workbench.index import canonical,input_sha,connect,schema,put_sample
from workbench.observations import build
from workbench.service import Service
from workbench.store import GoldStore

class ObservationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.base=self.root/'private';self.base.mkdir();self.index=self.root/'index.sqlite'
        with connect(self.index) as c:schema(c);put_sample(c,'stage3',{'id':'original','text':'printf original','context':None,'group_id':'original'})
        self.gold=GoldStore(self.root/'gold',['file_read']);self.service=Service(self.root,self.index,self.gold)
        samples=[];facts=[]
        for i,text in enumerate(['printf local','curl --token fixture-only','printf protected-fixture']):
            sha=input_sha(text,None);sid='local-'+sha;samples.append({'id':sid,'text':text,'context_json':'null','group_id':'group'})
            facts.append({'id':sid,'source_json':canonical({'input_sha256':sha,'review_visible':True,'sensitivity_flags':['fixture_secret'] if i==1 else [],'protected_input_overlap':i==2,'human_gold':False})})
        views={}
        for name,rows in [('samples',samples),('events',[]),('provenance',facts)]:
            raw=gzip.compress(''.join(canonical(r)+'\n' for r in rows).encode(),mtime=0);path=self.base/(name+'.jsonl.gz');path.write_bytes(raw);views[name]={'path':path.name,'sha256':hashlib.sha256(raw).hexdigest(),'rows':len(rows)}
        self.manifest={'private_local_only':True,'human_gold':False,'views':views};self.save_manifest();self.sid=samples[0]['id']
    def save_manifest(self):
        self.manifest.pop('identity',None);self.manifest['identity']=hashlib.sha256(canonical(self.manifest).encode()).hexdigest();(self.base/'manifest.json').write_text(canonical(self.manifest))
    def tearDown(self):self.temp.cleanup()
    def test_only_safe_unprotected_inputs_visible_and_no_human_events(self):
        summary=build(self.root,self.base);self.assertEqual(summary['indexed_visible_rows'],1)
        rows=self.service.list({'stage':'local'});self.assertEqual(rows['total'],1);self.assertIsNone(rows['rows'][0]['machine_choice']);self.assertIsNone(self.service.sample('local',self.sid)['review']);self.assertFalse(self.gold.events.exists())
        self.assertEqual(self.service.list({'stage':'stage3'})['total'],1)
    def test_machine_reference_stays_separate_from_manual_labels(self):
        path=self.root/'predictions.jsonl';value={'sample_id':self.sid,'status':'predicted','model_output':{'model_id':'fixture-model','verdict_order':['non_malicious','malicious'],'verdict_probabilities':[.8,.2],'verdict':'non_malicious'}};path.write_text(canonical(value)+'\n')
        build(self.root,self.base,path);reference=self.service.evidence('local',self.sid,'teachers')['data'][0]
        self.assertEqual(reference['record_kind'],'local_model_reference');self.assertFalse(reference['human_gold']);self.assertNotIn('evidence_sufficient',reference['response']['answers']);self.assertIsNone(self.service.sample('local',self.sid)['review'])
    def test_broken_source_does_not_replace_existing_observation_index(self):
        build(self.root,self.base);self.manifest['views']['samples']['sha256']='bad';self.save_manifest()
        with self.assertRaises(ValueError):build(self.root,self.base)
        self.assertEqual(self.service.list({'stage':'local'})['total'],1)
    def test_local_user_review_exports_only_explicit_fields(self):
        build(self.root,self.base);sample=self.service.sample('local',self.sid)
        self.gold.save(sample,{'input_sha256':sample['input_sha'],'expected_revision':0,'status':'gold','verdict':None,'binary_risk':None,'evidence_sufficient':False,'rationale':'隔离测试：缺乏完整执行证据。','reviewer':'测试审阅者','actions':{'file_read':None}})
        row=json.loads(self.service.export());self.assertEqual(row['stage'],'local');self.assertEqual(row['gold_fields'],['evidence_sufficient']);self.assertIsNone(row['labels']['binary_risk']);self.assertEqual(row['text'],'printf local')

if __name__=='__main__':unittest.main()

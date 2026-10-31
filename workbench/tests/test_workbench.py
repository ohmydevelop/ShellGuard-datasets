"""人工事件的持久化、空标签、并发修订和HTTP写入边界。"""
import concurrent.futures,hashlib,json,sqlite3,tempfile,threading,unittest,urllib.request,urllib.error
from pathlib import Path
from workbench.index import schema,connect,put_sample,canonical,input_sha
from workbench.store import GoldStore,ConflictError,ValidationError
from workbench.service import Service
from workbench.server import AppServer

class WorkbenchCase(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.index=self.root/'index.sqlite';self.actions=['file_read','network_connect']
        c=connect(self.index);schema(c);self.raw={'id':'fixture','text':'printf \'<img src=x onerror=alert(1)>\'','context':None,'group_id':'family'};put_sample(c,'stage3',self.raw);put_sample(c,'stage2',{'id':'second','text':'cat /tmp/example','group_id':'group2'},'test');c.execute("INSERT INTO search(search) VALUES('rebuild')");c.execute("INSERT INTO meta VALUES('summary',?)",(canonical({'counts':{'stage2':1,'stage3':1}}),));c.execute("INSERT INTO meta VALUES('fingerprint','\"fixture\"')");c.commit();c.close()
        self.gold=GoldStore(self.root/'gold',self.actions);self.service=Service(self.root,self.index,self.gold);self.sample=self.service.sample('stage3','fixture')
    def tearDown(self):self.temp.cleanup()
    def payload(self,**changes):
        value={'expected_revision':0,'input_sha256':self.sample['input_sha'],'status':'gold','verdict':'benign','rationale':'仅输出原始字符串，没有执行其中的内容。','reviewer':'测试审阅者','actions':{'file_read':None,'network_connect':None},'reference_seen':False};value.update(changes);return value
    def test_gold_keeps_unknown_actions_and_original_text(self):
        self.gold.save(self.sample,self.payload());rows=[json.loads(x) for x in self.service.export().decode().splitlines()];self.assertEqual(len(rows),1);self.assertEqual(rows[0]['text'],self.raw['text']);self.assertEqual(rows[0]['labels']['actions'],{'file_read':None,'network_connect':None});self.assertEqual(rows[0]['gold_fields'],['verdict']);self.assertEqual(rows[0]['source_split'],'unsplit')
    def test_binary_and_ternary_are_independent_explicit_tasks(self):
        self.gold.save(self.sample,self.payload(verdict='suspicious',binary_risk='non_malicious',evidence_sufficient=True))
        row=json.loads(self.service.export());self.assertEqual(row['labels']['verdict'],'suspicious');self.assertEqual(row['labels']['binary_risk'],'non_malicious');self.assertIs(row['labels']['evidence_sufficient'],True)
        self.assertEqual(row['gold_fields'],['verdict','binary_risk','evidence_sufficient'])
    def test_insufficient_evidence_is_gold_without_fabricating_binary_label(self):
        self.gold.save(self.sample,self.payload(verdict=None,binary_risk=None,evidence_sufficient=False))
        row=json.loads(self.service.export());self.assertIsNone(row['labels']['verdict']);self.assertIsNone(row['labels']['binary_risk']);self.assertIs(row['labels']['evidence_sufficient'],False)
        self.assertEqual(row['gold_fields'],['evidence_sufficient']);self.assertIs(self.service.sample('stage3','fixture')['review']['evidence_sufficient'],False)
    def test_invalid_binary_evidence_combinations_never_append(self):
        for change in [{'binary_risk':'malicious','evidence_sufficient':None},{'binary_risk':'malicious','evidence_sufficient':False},{'binary_risk':None,'evidence_sufficient':True},{'evidence_sufficient':1},{'binary_risk':'unknown'}]:
            with self.subTest(change=change),self.assertRaises(ValidationError):self.gold.save(self.sample,self.payload(**change))
        self.assertFalse(self.gold.events.exists())
    def test_omitted_new_fields_preserve_review_and_explicit_null_clears(self):
        self.gold.save(self.sample,self.payload(binary_risk='malicious',evidence_sufficient=True))
        self.gold.save(self.sample,self.payload(expected_revision=1,verdict='suspicious'))
        review=self.service.sample('stage3','fixture')['review'];self.assertEqual(review['binary_risk'],'malicious');self.assertIs(review['evidence_sufficient'],True)
        self.gold.save(self.sample,self.payload(expected_revision=2,binary_risk=None,evidence_sufficient=None))
        row=json.loads(self.service.export());self.assertIsNone(row['labels']['binary_risk']);self.assertEqual(row['gold_fields'],['verdict'])
    def test_legacy_event_replay_keeps_new_tasks_null_and_ledger_unchanged(self):
        self.gold.save(self.sample,self.payload());event=json.loads(self.gold.events.read_text());event['payload'].pop('binary_risk');event['payload'].pop('evidence_sufficient');event.pop('event_sha256');event['event_sha256']=hashlib.sha256(canonical(event).encode()).hexdigest();self.gold.events.write_text(canonical(event)+'\n');original=self.gold.events.read_bytes()
        for suffix in ['', '-wal','-shm']:Path(str(self.gold.db)+suffix).unlink(missing_ok=True)
        restored=GoldStore(self.gold.directory,self.actions);service=Service(self.root,self.index,restored);review=service.sample('stage3','fixture')['review']
        self.assertIsNone(review['binary_risk']);self.assertIsNone(review['evidence_sufficient']);self.assertEqual(self.gold.events.read_bytes(),original);self.assertEqual(json.loads(service.export())['gold_fields'],['verdict'])
    def test_actions_only_can_be_explicit_gold_without_any_risk_target(self):
        self.gold.save(self.sample,self.payload(verdict=None,actions={'file_read':False}))
        row=json.loads(self.service.export());self.assertEqual(row['gold_fields'],['actions.file_read']);self.assertIsNone(row['labels']['binary_risk']);self.assertIsNone(row['labels']['evidence_sufficient'])
    def test_missing_rationale_reviewer_and_choice_cannot_be_gold(self):
        for change in [{'rationale':''},{'reviewer':''},{'verdict':None}]:
            with self.subTest(change=change),self.assertRaises(ValidationError):self.gold.save(self.sample,self.payload(**change))
        self.assertFalse(self.gold.events.exists())
    def test_input_identity_conflict_does_not_write(self):
        with self.assertRaises(ConflictError):self.gold.save(self.sample,self.payload(input_sha256='different'))
        self.assertFalse(self.gold.events.exists())
    def test_revision_conflict_does_not_overwrite(self):
        self.gold.save(self.sample,self.payload())
        with self.assertRaises(ConflictError):self.gold.save(self.sample,self.payload(verdict='malicious'))
        self.assertEqual(self.service.sample('stage3','fixture')['review']['verdict'],'benign');self.assertEqual(len(self.gold.events.read_text().splitlines()),1)
    def test_concurrent_updates_one_wins(self):
        def save(_):
            try:self.gold.save(self.sample,self.payload());return True
            except ConflictError:return False
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:self.assertEqual(sum(pool.map(save,range(2))),1)
    def test_partial_review_does_not_export(self):
        self.gold.save(self.sample,self.payload(status='draft',verdict=None,reviewer='',rationale=''))
        with self.assertRaises(ValidationError):self.service.export()
        self.gold.save(self.sample,self.payload(status='review',expected_revision=1))
        with self.assertRaises(ValidationError):self.service.export()
    def test_reference_exposure_stays_recorded(self):
        self.gold.save(self.sample,self.payload(reference_seen=True));self.gold.save(self.sample,self.payload(expected_revision=1,reference_seen=False));self.assertTrue(self.service.sample('stage3','fixture')['review']['reference_seen'])
    def test_explicit_negative_is_gold_but_null_is_not(self):
        self.gold.save(self.sample,self.payload(actions={'file_read':False,'network_connect':None}));row=json.loads(self.service.export().decode());self.assertEqual(row['labels']['actions']['file_read'],False);self.assertIn('actions.file_read',row['gold_fields']);self.assertNotIn('actions.network_connect',row['gold_fields'])
    def test_event_replay_restores_reviews_and_manual_samples(self):
        manual=self.gold.create({'text':'echo hello','context':None});self.gold.save(self.sample,self.payload());db=self.gold.db
        for suffix in ['', '-wal','-shm']:Path(str(db)+suffix).unlink(missing_ok=True)
        restored=GoldStore(self.gold.directory,self.actions);service=Service(self.root,self.index,restored);self.assertEqual(service.sample('stage3','fixture')['review']['status'],'gold');self.assertEqual(service.sample('manual',manual['id'])['text'],'echo hello');self.assertEqual(len(json.loads(service.export())['gold_fields']),1)
    def test_corrupted_event_cannot_be_silently_replayed(self):
        self.gold.save(self.sample,self.payload());event=json.loads(self.gold.events.read_text());event['payload']['verdict']='malicious';self.gold.events.write_text(canonical(event)+'\n');db=self.gold.db
        for suffix in ['', '-wal','-shm']:Path(str(db)+suffix).unlink(missing_ok=True)
        with self.assertRaises(ValidationError):GoldStore(self.gold.directory,self.actions)
    def test_stage_split_preserved_and_search_is_parameterized(self):
        result=self.service.list({'stage':'stage2','split':'test','q':'cat'});self.assertEqual(result['total'],1);self.assertEqual(result['rows'][0]['split'],'test');self.assertEqual(self.service.list({'stage':'stage3','q':'\" OR 1=1 --'})['total'],0)
    def test_manual_duplicate_is_rejected(self):
        self.gold.create({'text':'echo custom','context':None})
        with self.assertRaises(ConflictError):self.gold.create({'text':'echo custom','context':None})
    def test_manual_context_normalized_without_losing_input_identity(self):
        manual=self.gold.create({'text':'cat /tmp/x','context':{'authorization':{'operations':['file_read','file_read'],'state':'allowed','resource_scope':'/tmp'}}})
        sample=self.service.sample('manual',manual['id']);self.assertIsNone(sample['context']['process']);self.assertEqual(sample['context']['authorization']['operations'],['file_read']);self.assertEqual(sample['input_sha'],input_sha(sample['text'],sample['context']))
    def test_arbitrary_context_is_rejected_instead_of_silently_dropped(self):
        with self.assertRaises(ValidationError):self.gold.create({'text':'echo x','context':{'unrecognized':'evidence'}})
    def test_gold_revised_to_draft_stops_exporting_until_reconfirmed(self):
        self.gold.save(self.sample,self.payload());self.gold.save(self.sample,self.payload(expected_revision=1,status='draft',verdict='suspicious'))
        with self.assertRaises(ValidationError):self.service.export()
    def test_status_filter_matches_only_current_input_and_does_not_duplicate_rows(self):
        self.assertEqual(self.service.list({'stage':'stage3','status':'pending'})['total'],1)
        self.gold.save(self.sample,self.payload())
        self.assertEqual(self.service.list({'stage':'stage3','status':'gold'})['total'],1)
        self.assertEqual(self.service.list({'stage':'stage3','status':'pending'})['total'],0)
        self.assertEqual(self.service.list({'stage':'stage2','status':'pending'})['total'],1)
    def test_pagination_retains_explicit_sort_order(self):
        manual=[self.gold.create({'text':text,'context':None}) for text in ['echo x','echo a little longer','echo medium']]
        result=self.service.list({'stage':'manual','sort':'longest','limit':2});self.assertEqual([r['id'] for r in result['rows']],[manual[1]['id'],manual[2]['id']]);self.assertEqual(self.service.list({'stage':'manual','sort':'longest','limit':2,'page':2})['rows'][0]['id'],manual[0]['id'])
    def test_wildcard_binding_accepts_destination_ip_and_same_origin_write(self):
        server=AppServer(('0.0.0.0',0),self.service);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();base=f'http://127.0.0.2:{server.server_port}';client=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with client.open(base+'/api/meta') as response:token=json.load(response)['token']
            raw=json.dumps(self.payload(stage='stage3',id='fixture')).encode()
            with client.open(urllib.request.Request(base+'/api/reviews',data=raw,headers={'Content-Type':'application/json','X-Workspace-Token':token,'Origin':base})) as response:self.assertEqual(json.load(response)['status'],'gold')
            for headers in [{'Host':f'192.0.2.1:{server.server_port}'},{'Host':f'evil.example:{server.server_port}'}]:
                with self.assertRaises(urllib.error.HTTPError) as error:client.open(urllib.request.Request(base+'/api/meta',headers=headers))
                self.assertEqual(error.exception.code,403)
        finally:server.shutdown();server.server_close();thread.join()
    def test_http_requires_token_and_blocks_host_rebinding(self):
        server=AppServer(('127.0.0.1',0),self.service);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();base=f'http://127.0.0.1:{server.server_port}'
        try:
            payload=self.payload(stage='stage3',id='fixture');raw=json.dumps(payload).encode()
            with self.assertRaises(urllib.error.HTTPError) as error:urllib.request.urlopen(urllib.request.Request(base+'/api/reviews',data=raw,headers={'Content-Type':'application/json'}))
            self.assertEqual(error.exception.code,403)
            with self.assertRaises(urllib.error.HTTPError) as error:urllib.request.urlopen(urllib.request.Request(base+'/api/meta',headers={'Host':'evil.example'}))
            self.assertEqual(error.exception.code,403)
            with self.assertRaises(urllib.error.HTTPError) as error:urllib.request.urlopen(urllib.request.Request(base+'/api/reviews',data=raw,headers={'Content-Type':'application/json','X-Workspace-Token':server.token,'Origin':'https://evil.example'}))
            self.assertEqual(error.exception.code,403)
            with urllib.request.urlopen(urllib.request.Request(base+'/api/reviews',data=raw,headers={'Content-Type':'application/json','X-Workspace-Token':server.token})) as response:self.assertEqual(json.load(response)['status'],'gold')
        finally:server.shutdown();server.server_close();thread.join()
if __name__=='__main__':unittest.main()

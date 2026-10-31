"""真实Chrome检查二分类/证据充分性；只写临时样本和人工账本。"""
import argparse,json,tempfile,threading
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from workbench.index import connect,schema,put_sample,canonical
from workbench.store import GoldStore
from workbench.service import Service
from workbench.server import AppServer,ACTION_NAMES

def main(host,report):
    root=Path(__file__).resolve().parents[2];screens=root/'.cache';screens.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='shellguard-binary-gold-') as directory:
        temp=Path(directory);(temp/'stage3').mkdir();(temp/'stage3/manifest.json').write_text(json.dumps({'counts':{'samples':1,'full_jev_classification_available':1}}))
        index=temp/'index.sqlite'
        with connect(index) as c:
            schema(c);put_sample(c,'stage3',{'id':'fixture','text':"printf '%s\\n' 'binary-review-engineering-fixture'",'context':None,'group_id':'fixture-family'})
            c.execute("INSERT INTO search(search) VALUES('rebuild')")
            c.execute("INSERT INTO meta VALUES('fingerprint','\"fixture\"')")
            summary={'counts':{'stage2':0,'stage3':1},'risk':{},'risk_records':0,'priority':{'disagreement':0},'groups':{'stage2':0,'stage3':1},'actions':{a:{'yes':0} for a in ACTION_NAMES},'lengths':{'stage3':[{'count':1,'label':'fixture'}]}}
            c.execute("INSERT INTO meta VALUES('summary',?)",(canonical(summary),))
        gold=GoldStore(temp/'gold',list(ACTION_NAMES));service=Service(temp,index,gold);server=AppServer(('0.0.0.0',0),service)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();base=f'http://{host}:{server.server_port}';errors=[]
        try:
            with sync_playwright() as p:
                browser=p.chromium.launch(executable_path='/usr/bin/google-chrome',headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
                context=browser.new_context(viewport={'width':1440,'height':1050},accept_downloads=True);page=context.new_page();page.on('pageerror',lambda e:errors.append(str(e)))
                page.goto(base+'/#/review?stage=stage3&id=fixture');page.wait_for_selector('#binary-review')
                assert page.locator('.verdict-option[aria-pressed=true]').count()==0
                expect(page.locator('[data-action=binary-risk][data-value=non_malicious]')).to_be_disabled()
                page.locator('[data-action=evidence][data-value=false]').click();page.locator('#rationale').fill('隔离工程测试：当前缺少决定性证据，不强制赋予恶意性。');page.locator('#reviewer').fill('浏览器隔离测试')
                page.get_by_role('button',name='保存草稿',exact=True).click();expect(page.locator('#review-status-tag')).to_contain_text('草稿');expect(page.get_by_role('button',name='保存草稿',exact=True)).to_be_enabled()
                page.reload();page.wait_for_selector('#binary-review');expect(page.locator('[data-action=evidence][data-value=false]')).to_have_attribute('aria-pressed','true')
                expect(page.locator('[data-action=binary-risk][data-value=malicious]')).to_be_disabled()
                page.locator('[data-action=evidence][data-value=true]').click();page.locator('[data-action=binary-risk][data-value=non_malicious]').click();page.locator('.verdict-option[data-value=suspicious]').click()
                page.get_by_role('button',name='保存草稿',exact=True).click();expect(page.get_by_role('button',name='保存草稿',exact=True)).to_be_enabled();page.reload();page.wait_for_selector('#binary-review')
                expect(page.locator('[data-action=binary-risk][data-value=non_malicious]')).to_have_attribute('aria-pressed','true');expect(page.locator('.verdict-option[data-value=suspicious]')).to_have_attribute('aria-pressed','true')
                page.locator('[data-action=clear-verdict]').click();page.screenshot(path=str(screens/'binary-review-wide.png'),full_page=True,animations='disabled')
                page.get_by_role('button',name='确认并下一条',exact=True).click();page.wait_for_selector('#status-filter')
                with page.expect_download() as download:page.get_by_role('button',name='导出金标',exact=True).click()
                row=json.loads(Path(download.value.path()).read_text());assert row['labels']['binary_risk']=='non_malicious' and row['labels']['evidence_sufficient'] is True and row['labels']['verdict'] is None
                assert row['gold_fields']==['binary_risk','evidence_sufficient']
                page.locator('tbody tr').first.click();page.wait_for_selector('#binary-review');page.locator('[data-action=evidence][data-value=false]').click()
                expect(page.locator('[data-action=binary-risk][data-value=null]')).to_have_attribute('aria-pressed','true')
                page.set_viewport_size({'width':390,'height':844});assert not page.evaluate('document.documentElement.scrollWidth>innerWidth')
                page.screenshot(path=str(screens/'binary-review-mobile.png'),full_page=True,animations='disabled')
                page.locator('#rationale').fill('隔离工程测试：修订为证据不足，二分类必须保持未判定。');page.get_by_role('button',name='确认并下一条',exact=True).click();page.wait_for_selector('#status-filter')
                with page.expect_download() as download:page.get_by_role('button',name='导出金标',exact=True).click()
                row=json.loads(Path(download.value.path()).read_text());assert row['labels']['binary_risk'] is None and row['labels']['evidence_sufficient'] is False;assert row['gold_fields']==['evidence_sufficient']
                assert not errors,errors;browser.close()
            from datasets import load_dataset
            ds=load_dataset(str(gold.directory),streaming=True)['unsplit'];assert list(ds)==[row]
            assert ds.features['labels']['binary_risk'].dtype=='string' and ds.features['labels']['evidence_sufficient'].dtype=='bool'
            result={'passed':True,'real_browser':'Chrome','host':host,'all_writes_temporary':True,'binary_ternary_independent':True,'evidence_false_restored':True,'insufficient_binary_null':True,'draft_reload':True,'explicit_gold_fields':True,'hf_rows_equal':True,'nullable_string_bool_preserved':True,'mobile_horizontal_overflow':False,'javascript_errors':errors,'production_gold_created':0}
            if report:report.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
            print(json.dumps(result,ensure_ascii=False))
        finally:server.shutdown();server.server_close();thread.join()

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--host',required=True);p.add_argument('--report',type=Path);a=p.parse_args();main(a.host,a.report)

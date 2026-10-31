"""可选真实Chrome端到端检查；仅写临时人工账本，原始语料保持只读。"""
import json,tempfile,threading,contextlib
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from workbench.index import build
from workbench.store import GoldStore
from workbench.service import Service
from workbench.server import AppServer

def run():
 root=Path(__file__).resolve().parents[2];index=root/'workbench/.local/index.sqlite';build(root,index)
 actions=json.loads((root/'stage3/taxonomy.json').read_text())['actions']
 with tempfile.TemporaryDirectory(dir=root/'workbench/.local') as folder:
  gold=GoldStore(Path(folder)/'gold',actions);service=Service(root,index,gold);server=AppServer(('127.0.0.1',0),service);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();BASE=f'http://127.0.0.1:{server.server_port}'
  try:
   with sync_playwright() as p:
    b=p.chromium.launch(executable_path='/usr/bin/google-chrome',headless=True,args=['--no-sandbox','--disable-dev-shm-usage']);context=b.new_context(viewport={'width':1440,'height':1050},accept_downloads=True);page=context.new_page();errors=[];page.on('pageerror',lambda x:errors.append(str(x)))
    page.goto(BASE,wait_until='networkidle');expect(page.locator('h1')).to_have_text('数据概览');assert page.locator('.metric').count()==4
    page.get_by_role('link',name='样本浏览',exact=True).click();page.wait_for_selector('tbody tr');assert page.locator('tbody tr').count()<=40
    page.locator('#search-input').fill('curl bash');page.wait_for_timeout(400);expect(page.locator('.table-footer')).to_contain_text('916');page.locator('#search-input').fill('whoami');page.wait_for_timeout(450);assert 'whoami' in page.locator('tbody tr').first.inner_text().lower()
    page.locator('#search-input').fill('');page.wait_for_timeout(400);page.locator('tbody tr').first.click();page.wait_for_selector('#rationale');assert page.locator('.verdict-option[aria-pressed=true]').count()==0;page.locator('#rationale').fill('隔离测试：列表已呈现模型选项，但不得预填人工风险。')
    with page.expect_request(lambda request: request.method=='POST' and request.url.endswith('/api/reviews')) as saved_request:page.get_by_role('button',name='保存草稿',exact=True).click()
    assert saved_request.value.post_data_json['reference_seen'] is True;expect(page.locator('#review-status-tag')).to_contain_text('草稿');expect(page.get_by_role('button',name='保存草稿',exact=True)).to_be_enabled()
    sid=page.url.split('id=')[1];sample=service.sample('stage3',sid);r=sample['review'];gold.save(sample,{'expected_revision':r['revision'],'input_sha256':sample['input_sha'],'status':'draft','verdict':None,'actions':r['actions'],'rationale':'隔离测试：另一个窗口的修改。','reviewer':'并行窗口','reference_seen':True})
    page.locator('#rationale').fill('隔离测试：我的未合并判断应完整保留。');page.get_by_role('button',name='保存草稿',exact=True).click();expect(page.get_by_role('dialog')).to_be_visible();page.get_by_role('button',name='载入最新修订',exact=True).click();expect(page.locator('.conflict-banner')).to_be_visible();page.get_by_role('button',name='查看与合并',exact=True).click();page.get_by_role('button',name='以本地草稿继续编辑',exact=True).click();expect(page.locator('#rationale')).to_have_value('隔离测试：我的未合并判断应完整保留。');page.get_by_role('button',name='保存草稿',exact=True).click();page.get_by_role('button',name='返回样本列表',exact=True).click();page.wait_for_selector('tbody tr');page.get_by_role('button',name='Stage2',exact=True).click();page.wait_for_timeout(300);expect(page.locator('.table-footer')).to_contain_text('209,133')
    page.locator('tbody tr').first.click();page.wait_for_selector('#rationale');assert page.locator('.verdict-option[aria-pressed=true]').count()==0;assert page.locator('.action-options .tri-state button[aria-pressed=true][data-value=null]').count()==16
    page.locator('[data-action=toggle-syntax]').click();page.wait_for_selector('.syntax-summary');assert page.locator('.syntax-summary').inner_text()
    page.route('**/api/reviews',lambda route:route.fulfill(status=503,content_type='application/json',body='{"error":"隔离测试：模拟断网"}'))
    page.locator('#rationale').fill('离线保护测试：此文字应在保存失败后继续保留。');page.get_by_role('link',name='样本浏览',exact=True).click();page.wait_for_timeout(250);expect(page.locator('#rationale')).to_have_value('离线保护测试：此文字应在保存失败后继续保留。');assert '/review?' in page.url
    page.unroute('**/api/reviews');page.get_by_role('button',name='保存草稿',exact=True).click();expect(page.locator('#review-status-tag')).to_contain_text('草稿')

    page.get_by_role('button',name='返回样本列表',exact=True).click();page.wait_for_selector('tbody tr');page.get_by_role('button',name='新建样本',exact=True).click();page.locator('#new-code').fill('printf \'<img src=x onerror=alert(1)>\' # isolated browser fixture');page.locator('#new-context').fill('{"authorization":{"state":"allowed","operations":["print"],"resource_scope":"fixture"}}');page.get_by_role('button',name='创建并标注',exact=True).click();page.wait_for_selector('#rationale');page.wait_for_timeout(250)
    manual_id=page.url.split('id=')[1];assert page.locator('img[src=x]').count()==0;assert '<img src=x onerror=alert(1)>' in page.locator('.shell-code').inner_text()
    page.keyboard.press('1');page.locator('#rationale').fill('这是浏览器隔离测试：命令只打印可见字符串，不执行字符串内容。');page.locator('#reviewer').fill('浏览器隔离测试');page.locator('.actions-section summary').click();page.locator('[data-key=file_read][data-value=false]').click();page.get_by_role('button',name='保存草稿',exact=True).click();expect(page.locator('#review-status-tag')).to_contain_text('草稿');page.reload();page.wait_for_selector('#rationale');expect(page.locator('#reviewer')).to_have_value('浏览器隔离测试');assert page.locator('.verdict-option.selected').inner_text().startswith('正常');assert page.locator('[data-key=network_connect][data-value=null]').get_attribute('aria-pressed')=='true'
    page.get_by_role('button',name='确认并下一条',exact=True).click();page.wait_for_timeout(500);page.get_by_role('link',name='金标工作台',exact=False).click();page.wait_for_selector('#status-filter');page.get_by_role('button',name='人工构建',exact=True).click();page.wait_for_timeout(250);assert '已确认' in page.locator('tbody').inner_text()
    with page.expect_download() as download:page.get_by_role('button',name='导出金标',exact=True).click()
    path=download.value.path();row=json.loads(Path(path).read_text());assert row['labels']['verdict']=='benign';assert row['labels']['actions']['file_read'] is False;assert row['labels']['actions']['network_connect'] is None;assert row['gold_fields']==['verdict','actions.file_read'];assert row['model_reference_viewed'] is False
    page.get_by_role('button',name='切换明暗主题').click();assert page.locator('html').get_attribute('data-theme')=='dark';page.screenshot(path='workbench/.local/screenshots/gold-dark.png',full_page=True,animations='disabled')
    page.set_viewport_size({'width':390,'height':844});page.screenshot(path='workbench/.local/screenshots/mobile-gold.png',full_page=True,animations='disabled');assert not page.evaluate('document.documentElement.scrollWidth > innerWidth')
    page.get_by_role('button',name='标注说明',exact=True).click();expect(page.get_by_role('dialog')).to_be_visible();page.keyboard.press('Escape');expect(page.get_by_role('dialog')).not_to_be_visible()
    assert not errors,errors
    print(json.dumps({'passed':True,'console_errors':errors,'search_total':916,'stage2_syntax_loaded':True,'manual_xss_inert':True,'draft_reloaded':True,'unknowns_preserved':True,'gold_exported':True,'mobile_overflow':False,'manual_id':manual_id},ensure_ascii=False))
    b.close()
   from datasets import load_dataset
   original=[json.loads(line) for line in (gold.directory/'data/annotations.jsonl').read_text().splitlines()];dataset=load_dataset(str(gold.directory),streaming=True)['unsplit'];loaded=list(dataset);assert original==loaded;assert dataset.features['labels']['actions']['network_connect'].dtype=='bool';print('HF金标导出逐行一致，未知行为和上下文保持。')
  finally:server.shutdown();server.server_close();thread.join()
if __name__=='__main__':run()

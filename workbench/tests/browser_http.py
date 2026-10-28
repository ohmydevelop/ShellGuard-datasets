"""普通局域网HTTP回归：--host指定本机局域网IP；所有写入使用临时gold。"""
import argparse,json,ipaddress,tempfile,threading,time
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
from playwright.sync_api import sync_playwright,expect
from workbench.server import AppServer
from workbench.service import Service
from workbench.store import GoldStore


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--host',required=True);args=parser.parse_args()
    if ipaddress.ip_address(args.host).is_loopback:parser.error('必须使用局域网IP，以覆盖非安全上下文；不能用回环地址替代。')
    root=Path(__file__).resolve().parents[2]
    with tempfile.TemporaryDirectory(prefix='shellguard-http-gold-') as tmp:
        actions=json.loads((root/'stage3/taxonomy.json').read_text())['actions'];gold=GoldStore(Path(tmp)/'gold',actions);service=Service(root,root/'workbench/.local/index.sqlite',gold)
        server=AppServer(('0.0.0.0',0),service);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();base=f'http://{args.host}:{server.server_port}'
        try:
            with sync_playwright() as p:
                browser=p.chromium.launch(executable_path='/usr/bin/google-chrome',headless=True,args=['--no-sandbox','--no-proxy-server','--disable-dev-shm-usage']);context=browser.new_context(viewport={'width':1440,'height':1000});page=context.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
                start=time.perf_counter();page.goto(base);expect(page.locator('h1')).to_have_text('数据概览');ready_ms=round(1000*(time.perf_counter()-start),1)
                assert page.evaluate('isSecureContext') is False
                assert page.evaluate('typeof crypto.randomUUID')=='undefined'
                assert page.evaluate('typeof navigator.clipboard')=='undefined'
                tab=page.evaluate("sessionStorage.getItem('shellguard.tab')");assert tab and len(tab)==32
                page.reload();expect(page.locator('h1')).to_have_text('数据概览');assert page.evaluate("sessionStorage.getItem('shellguard.tab')")==tab
                second=context.new_page();second.goto(base);expect(second.locator('h1')).to_have_text('数据概览');assert second.evaluate("sessionStorage.getItem('shellguard.tab')")!=tab;second.close()
                page.get_by_role('link',name='样本浏览',exact=True).click();page.wait_for_selector('tbody tr');assert page.locator('tbody tr').count()<=40
                page.locator('#search-input').fill('curl bash');expect(page.locator('.table-footer')).to_contain_text('916');page.locator('tbody tr').first.click();page.wait_for_selector('#rationale')
                query=parse_qs(urlsplit(page.url).fragment.split('?',1)[1]);sample=service.sample(query['stage'][0],query['id'][0]);assert page.locator('.shell-code').inner_text()==sample['text']
                page.evaluate("""() => {const original=document.execCommand.bind(document);document.execCommand=(command,...args)=>{if(command==='copy')window.copiedText=document.activeElement.value;return original(command,...args);};}""")
                page.get_by_role('button',name='复制命令',exact=True).click();expect(page.locator('#toast-region')).to_contain_text('已复制');assert page.evaluate('window.copiedText')==sample['text']
                page.locator('#rationale').fill('隔离HTTP测试：普通局域网访问应能保存并恢复草稿。');page.locator('#reviewer').fill('局域网回归测试');page.get_by_role('button',name='保存草稿',exact=True).click();expect(page.locator('#review-status-tag')).to_contain_text('草稿');expect(page.get_by_role('button',name='保存草稿',exact=True)).to_be_enabled()
                page.reload();expect(page.locator('#rationale')).to_have_value('隔离HTTP测试：普通局域网访问应能保存并恢复草稿。');assert service.sample(sample['stage'],sample['id'])['review']['status']=='draft'
                assert not errors,errors
                failed=context.new_page();failed.route('**/app.js',lambda route:route.fulfill(status=200,content_type='text/javascript',body="throw new Error('隔离测试：模拟模块初始化失败');"));failed.goto(base);expect(failed.get_by_role('alert')).to_contain_text('工作台启动失败');expect(failed.get_by_role('button',name='刷新重试')).to_be_visible();assert '正在连接' not in failed.locator('#main').inner_text()
                failed.close();browser.close();print(json.dumps({'plain_http_ready_ms':ready_ms,'secure_context':False,'uuid_fallback':True,'copy_fallback':True,'reload_and_tab_isolation':True,'search_and_draft_save':True,'startup_failure_visible':True,'js_errors':errors,'all_writes_temporary':True},ensure_ascii=False))
        finally:server.shutdown();server.server_close();thread.join()


if __name__=='__main__':main()

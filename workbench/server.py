#!/usr/bin/env python3
"""本地只读数据与人工金标平台：python3 -m workbench.server。"""
import argparse,gzip,hmac,json,mimetypes,secrets,sys
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs,urlsplit,unquote
from .index import build,canonical,input_sha,normalize_context
from .service import Service
from .store import GoldStore,ValidationError,ConflictError

ACTION_NAMES={'execute_interpreter':'解释器执行','download_execute':'下载后执行','dynamic_execution':'动态执行','network_fetch':'网络获取','network_upload':'网络上传','network_connect':'网络连接','network_listen':'网络监听','file_read':'文件读取','file_write':'文件写入','file_delete':'文件删除','file_permission_change':'文件权限修改','system_probe':'系统探测','process_control':'进程控制','service_control':'服务管理','privilege_change':'特权操作','data_archive':'数据归档'}
STATIC=Path(__file__).parent/'static'

class AppServer(ThreadingHTTPServer):
    daemon_threads=True
    def __init__(self,address,service):
        super().__init__(address,Handler);self.service=service;self.token=secrets.token_urlsafe(32)

class Handler(BaseHTTPRequestHandler):
    server_version='ShellGuard';protocol_version='HTTP/1.1'
    def setup(self):
        super().setup();self.connection.settimeout(15)
    def log_message(self,*args):pass
    def send(self,status,body,kind='application/json; charset=utf-8',headers=None):
        raw=body if isinstance(body,bytes) else canonical(body).encode();extra={}
        if len(raw)>2048 and 'gzip' in self.headers.get('Accept-Encoding',''):raw=gzip.compress(raw,compresslevel=1);extra['Content-Encoding']='gzip';extra['Vary']='Accept-Encoding'
        self.send_response(status)
        if self.close_connection:self.send_header('Connection','close')
        self.send_header('Content-Type',kind);self.send_header('Content-Length',str(len(raw)));self.send_header('Cache-Control','no-store' if kind.startswith('application/json') else 'no-cache');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer');self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        for k,v in {**extra,**(headers or {})}.items():self.send_header(k,v)
        self.end_headers()
        try:self.wfile.write(raw)
        except (BrokenPipeError,ConnectionResetError):pass
    def valid_host(self):
        host=self.headers.get('Host','');port=self.server.server_port
        local_ip=self.connection.getsockname()[0]
        return len(self.headers.get_all('Host',[]))==1 and host in {f'{local_ip}:{port}',f'127.0.0.1:{port}',f'localhost:{port}',f'[::1]:{port}'}
    def do_GET(self):
        try:
            if not self.valid_host():return self.send(403,{'error':'请使用工作台所在主机的IP地址访问'})
            url=urlsplit(self.path);path=unquote(url.path);service=self.server.service;parts=path.strip('/').split('/')
            if path=='/api/meta':
                return self.send(200,{'token':self.server.token,'actions':ACTION_NAMES,'risk_names':{'benign':'正常','suspicious':'可疑','malicious':'恶意'},'dataset_fingerprint':self._fingerprint(),'gold_directory':str(service.gold.directory)})
            if path=='/api/stats':return self.send(200,service.stats())
            if path=='/api/samples':return self.send(200,service.list({k:v[-1] for k,v in parse_qs(url.query).items()}))
            if len(parts) in {4,5} and parts[:2]==['api','samples']:
                stage,sid=parts[2:4]
                if len(parts)==4:return self.send(200,service.sample(stage,sid))
                if parts[4]=='history':return self.send(200,{'events':service.gold.history(stage,sid)})
                if parts[4] in {'teachers','source','syntax'}:return self.send(200,service.evidence(stage,sid,parts[4]))
            relative='index.html' if path=='/' else path.lstrip('/');file=(STATIC/relative).resolve()
            if not file.is_relative_to(STATIC.resolve()) or not file.is_file():return self.send(404,{'error':'页面不存在'})
            self.send(200,file.read_bytes(),mimetypes.guess_type(file.name)[0] or 'application/octet-stream')
        except (ValidationError,ValueError) as e:self.send(400,{'error':str(e)})
        except KeyError:self.send(404,{'error':'样本不存在'})
        except Exception as e:
            print('读取失败：'+repr(e),file=sys.stderr,flush=True);self.send(500,{'error':'读取失败，请查看本地服务日志。原始数据未改写。'})
    def _fingerprint(self):
        from .index import connect
        with connect(self.server.service.index) as c:return json.loads(c.execute("SELECT value FROM meta WHERE key='fingerprint'").fetchone()[0])
    def do_POST(self):
        self.close_connection=True
        try:
            origin=self.headers.get('Origin');host=self.headers.get('Host','')
            if not self.valid_host() or origin and origin!=f'http://{host}' or self.headers.get('Sec-Fetch-Site')=='cross-site' or not hmac.compare_digest(self.headers.get('X-Workspace-Token',''),self.server.token):return self.send(403,{'error':'写入请求需要当前工作台的同源会话'})
            if self.headers.get('Content-Type','').split(';')[0]!='application/json':return self.send(415,{'error':'请使用JSON请求'})
            try:length=int(self.headers.get('Content-Length','0'))
            except ValueError:return self.send(400,{'error':'请求长度不正确'})
            if not 0<length<=2_000_000:return self.send(413,{'error':'请求为空或过大'})
            body=json.loads(self.rfile.read(length),parse_constant=lambda x:(_ for _ in ()).throw(ValueError('非有限数值')))
            if not isinstance(body,dict):raise ValidationError('请求应为JSON对象')
            path=urlsplit(self.path).path;service=self.server.service
            if path=='/api/reviews':
                stage=body.get('stage');sid=body.get('id')
                if not isinstance(stage,str) or not isinstance(sid,str):raise ValidationError('缺少样本身份')
                return self.send(200,service.gold.save(service.sample(stage,sid),body))
            if path=='/api/manual':
                text=body.get('text');context=normalize_context(body.get('context'));body={**body,'context':context}
                if isinstance(text,str):
                    with service.connection() as c:existing=c.execute('SELECT stage,id FROM all_samples WHERE input_sha=? LIMIT 1',(input_sha(text,context),)).fetchone()
                    if existing:return self.send(200,{**dict(existing),'existing':True})
                return self.send(201,service.gold.create(body))
            if path=='/api/export':return self.send(200,service.export(),'application/x-ndjson; charset=utf-8',{'Content-Disposition':'attachment; filename="shellguard-gold.jsonl"'})
            self.send(404,{'error':'接口不存在'})
        except ConflictError as e:self.send(409,{'error':str(e)})
        except (ValidationError,ValueError,TypeError) as e:self.send(400,{'error':str(e)})
        except KeyError:self.send(404,{'error':'样本不存在'})
        except Exception as e:
            print('保存失败：'+repr(e),file=sys.stderr,flush=True);self.send(500,{'error':'保存失败，请保留当前内容并检查服务日志，不要删除人工事件账本。'})

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('command',nargs='?',choices=['serve','index'],default='serve');p.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1]);p.add_argument('--host',default='0.0.0.0',help='监听地址，默认0.0.0.0，可用主机IP访问');p.add_argument('--port',type=int,default=8787);p.add_argument('--gold-dir',type=Path);p.add_argument('--rebuild',action='store_true');a=p.parse_args();root=a.root.resolve();index=root/'workbench/.local/index.sqlite'
    if a.rebuild:
        if a.command!='index':p.error('--rebuild只用于停止服务后的index命令')
        for suffix in ['', '-wal','-shm']:Path(str(index)+suffix).unlink(missing_ok=True)
    build(root,index)
    if a.command=='index':return
    actions=json.loads((root/'stage3/taxonomy.json').read_text())['actions'];gold=GoldStore(a.gold_dir or root/'gold',actions);service=Service(root,index,gold);server=AppServer((a.host,a.port),service)
    print(f'ShellGuard工作台监听：http://{a.host}:{server.server_port}（通过主机IP访问）',flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()
if __name__=='__main__':main()

"""静态提取可确定的解释器输入并仅编译检查；不执行任何样本。"""
import ast,json,re,shutil,subprocess,sys
from pathlib import Path
import tree_sitter,tree_sitter_bash

NODE=Path(shutil.which('node') or '/usr/bin/node')
JS_CHECKER="""const fs=require('node:fs'),vm=require('node:vm');
const input=JSON.parse(fs.readFileSync(0,'utf8'));
const output=input.map(item=>{try{new vm.Script(item.code,{filename:'dataset-inline.js'});return {key:item.key,status:'syntax_valid'};}
catch(error){return {key:item.key,status:'syntax_error',error:error.name,message:error.message};}});
process.stdout.write(JSON.stringify({version:process.version,results:output}));"""

def parser():return tree_sitter.Parser(tree_sitter.Language(tree_sitter_bash.language()))

def literal(node,raw):
    """只解码不会触发Shell展开的词；不猜测变量、通配符或ANSI-C转义。"""
    value=raw[node.start_byte:node.end_byte].decode()
    if node.type=='raw_string' and value.startswith("'") and value.endswith("'"):return value[1:-1]
    if node.type=='concatenation':
        parts=[literal(child,raw) for child in node.named_children]
        return ''.join(parts) if all(part is not None for part in parts) else None
    if node.type=='string' and value.startswith('"') and value.endswith('"'):
        result=[];body=value[1:-1];i=0
        while i<len(body):
            char=body[i]
            if char=='\\' and i+1<len(body) and body[i+1] in '$`"\\\n':
                if body[i+1]!='\n':result.append(body[i+1])
                i+=2;continue
            if char in '$`':return None
            result.append(char);i+=1
        return ''.join(result)
    if node.type=='word' and re.fullmatch(r'[A-Za-z0-9_./:=+\-]+',value):return value
    return None

def extract(text):
    raw=text.encode();root=parser().parse(raw).root_node;items=[]
    if root.has_error:return [{'language':'bash','status':'outer_syntax_error','location':0}]
    def walk(node):
        if node.type=='command':
            name=node.child_by_field_name('name');command=raw[name.start_byte:name.end_byte].decode() if name else ''
            base=Path(command).name
            language='python' if re.fullmatch(r'python(?:[23](?:\.\d+)?)?',base) else 'javascript' if base in ['node','nodejs'] else base if base in ['ruby','perl'] else None
            if language:
                args=node.children_by_field_name('argument');values=[literal(arg,raw) for arg in args]
                item={'language':language,'location':node.start_byte,'status':'input_not_statically_resolved','command':base}
                flag='-c' if language=='python' else '-e';position=next((i for i,v in enumerate(values) if v==flag or (language=='javascript' and v=='--eval')),None)
                if language in ['ruby','perl']:item['status']='parser_not_implemented'
                elif language=='python' and base.startswith('python2'):item['status']='unsupported_python2_grammar'
                elif language=='javascript' and any(v and v.startswith('--input-type=') and v!='--input-type=commonjs' for v in values):item['status']='unsupported_javascript_module_mode'
                elif position is not None:
                    allowed=['-u','-I','-B','-E','-s','-S','-O','-OO','-q'] if language=='python' else ['--no-warnings','--trace-warnings','--input-type=commonjs']
                    if any(value not in allowed for value in values[:position]):item['status']='ambiguous_interpreter_options'
                    elif position+1<len(values) and values[position+1] is not None:item.update(status='ready',code=values[position+1],input_kind='literal_inline')
                    else:item['status']='dynamic_or_missing_inline_code'
                elif node.parent and node.parent.type=='redirected_statement' and all(v in ['-','-u','-I','-B'] for v in values):
                    redirects=[c for c in node.parent.named_children if c.type.endswith('_redirect')]
                    if len(redirects)==1 and redirects[0].type=='heredoc_redirect':
                        redir=redirects[0];start=next((c for c in redir.named_children if c.type=='heredoc_start'),None);body=next((c for c in redir.named_children if c.type=='heredoc_body'),None)
                        delimiter=raw[start.start_byte:start.end_byte].decode() if start else ''
                        trailing=raw[start.end_byte:body.start_byte].decode().strip() if start and body else ''
                        prefix=raw[redir.start_byte:start.start_byte].decode().strip() if start else ''
                        if trailing:item['status']='heredoc_has_unresolved_trailing_arguments'
                        elif prefix not in ['<<','<<-','0<<','0<<-']:item['status']='heredoc_not_proven_stdin'
                        elif body and len(delimiter)>1 and delimiter[0] in ['\"',"'"] and delimiter[-1]==delimiter[0]:
                            code=raw[body.start_byte:body.end_byte].decode()
                            if raw[redir.start_byte:redir.end_byte].lstrip().startswith(b'<<-'):code=''.join(line.lstrip('\t') for line in code.splitlines(keepends=True))
                            item.update(status='ready',code=code,input_kind='quoted_heredoc')
                        else:item['status']='expanding_or_unresolved_heredoc'
                elif language=='python' and '-m' in values:item['status']='external_module_not_checked'
                items.append(item)
        for child in node.named_children:walk(child)
    walk(root);return items

def python_syntax(code):
    try:
        tree=ast.parse(code,filename='<dataset-inline>',mode='exec');compile(tree,'<dataset-inline>','exec',dont_inherit=True)
        return {'status':'syntax_valid'}
    except (SyntaxError,ValueError) as error:
        return {'status':'syntax_error','error':type(error).__name__,'message':getattr(error,'msg',str(error)),'line':getattr(error,'lineno',None)}

def javascript_syntax(items,node=NODE):
    if not items:return {'version':None,'results':[]}
    if not node.is_file():return {'version':None,'results':[{'key':r['key'],'status':'parser_unavailable'} for r in items]}
    # NODE_OPTIONS等外部钩子不传入；启动的只含固定编译器程序，样本只由stdin进入。
    result=subprocess.run([str(node),'-e',JS_CHECKER],input=json.dumps(items),text=True,capture_output=True,
        env={'PATH':str(node.parent)+':/usr/bin:/bin','LANG':'C.UTF-8','TZ':'UTC'},timeout=30,check=True)
    value=json.loads(result.stdout);assert len(value['results'])==len(items) and [r['key'] for r in value['results']]==[r['key'] for r in items]
    return value

def audit_samples(samples,node=NODE):
    observations=[];javascript=[]
    for sample in samples:
        for index,item in enumerate(extract(sample['text'])):
            value={**item,'sample_id':sample['id'],'key':sample['id']+':'+str(index),'reachability':'not_proven'}
            if value['status']=='ready':
                if value['language']=='python':value.update(python_syntax(value['code']))
                else:javascript.append({'key':value['key'],'code':value['code']})
            observations.append(value)
    js=javascript_syntax(javascript,node);results={r['key']:r for r in js['results']}
    for item in observations:
        if item['key'] in results:item.update(results[item['key']])
        if 'code' in item:item['code_sha256']=__import__('hashlib').sha256(item['code'].encode()).hexdigest()
        item.pop('code',None)
    return {'observations':observations,'python_version':sys.version.split()[0],'node_version':js['version'],
        'scope':'仅静态可确定的Python3/JavaScript脚本输入语法；不证明可达性、运行成功、依赖存在或标签正确；其余语言/动态代码保持未验证','sample_execution':False}

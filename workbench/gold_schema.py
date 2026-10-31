"""人工导出的显式HF字段类型，避免全null行为被推断为不可变null类型。"""
import copy,json
from pathlib import Path

def value(dtype='string'):return {'_type':'Value','dtype':dtype}
def strings():return {'_type':'List','feature':value()}
def features(root,actions):
    path=Path(root)/'stage3/features.json'
    context=copy.deepcopy(json.loads(path.read_text())['data']['context']) if path.exists() else {'authorization':{'operations':strings(),'resource_scope':value(),'state':value()},'process':{'executable':value(),'parent_executable':value(),'parent_cmdline':value(),'network_application_ancestor':value('bool')}}
    fields={k:value() for k in ['id','stage','source_split','text','group_id','input_sha256','reviewer','rationale','reviewed_at']}
    fields.update({'context':context,'labels':{'verdict':value(),'binary_risk':value(),'evidence_sufficient':value('bool'),'actions':{a:value('bool') for a in actions}},'gold_fields':strings(),'revision':value('int64'),'model_reference_viewed':value('bool')})
    return fields

def field(name,feature):
    if feature.get('_type')=='Value':return {'name':name,'dtype':feature['dtype']}
    if feature.get('_type')=='List':return {'name':name,'list':feature['feature']['dtype']}
    return {'name':name,'struct':[field(k,v) for k,v in feature.items()]}

def card(root,actions):
    return {'license':'other','configs':[{'config_name':'gold','default':True,'data_files':[{'split':'unsplit','path':'data/annotations.jsonl'}]}],'dataset_info':[{'config_name':'gold','features':[field(k,v) for k,v in features(root,actions).items()]}]}

import offline as m
import tempfile, subprocess, sys, os, json
from pathlib import Path
with tempfile.TemporaryDirectory(dir='.') as d:
    root=Path(d).absolute()
    for f in ['艺术电影/样本.mkv','艺术电影/样本.zh.srt','美剧/S01E02.mp4','独立电影/样本.mov','未分.avi']:
        p=root/f
        p.parent.mkdir(exist_ok=True)
        p.touch()
    rows,skip=m.scan(root)
    assert len(rows)==4 and not skip and sum(r[2] for r in rows)==1
    assert {r[0] for r in rows}=={'艺术电影','电视剧','独立电影','待核对'}
    for val in [r'\\example\share',root.anchor,'../']:
        try: m.local_root(val)
        except ValueError: continue
        raise AssertionError()
    calls=[('initialize',{}),('tools/list',{}),('tools/call',{'name':'media_counts'}),('tools/call',{'name':'delete'}),('tools/call',{'name':'media_counts','arguments':{'path':'..'}})]
    data=''.join(json.dumps(dict(jsonrpc='2.0',id=i,method=a,params=b))+'\n' for i,(a,b) in enumerate(calls))
    result=subprocess.check_output([sys.executable,'-I','-B','offline.py','--mcp'],input=data.encode(),env=dict(os.environ,LONE_MEDIA_ROOT=str(root)))
    replies=list(map(json.loads,result.splitlines()))
    assert len(replies)==5 and len(replies[1]['result']['tools'])==1
    summary=replies[2]['result']['content'][0]['text']
    assert sum(json.loads(summary)['counts'].values())==4 and '样本' not in summary
    assert all('error' in r for r in replies[3:])
    assert m.scan(root)==(rows,0)
    print('PASS')

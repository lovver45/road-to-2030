import json, hashlib, datetime, concurrent.futures, re
from pathlib import Path
from urllib.parse import urljoin, urlparse, parse_qs
import requests
from bs4 import BeautifulSoup
ROOT=Path(__file__).resolve().parents[1]
path=ROOT/'monitor.json'
sources=json.loads((ROOT/'scripts/sources.json').read_text())
old=json.loads(path.read_text()) if path.exists() else {}
now=datetime.datetime.now(datetime.timezone.utc).isoformat()
def get(url):
    r=requests.get(url,timeout=(10,35),headers={'User-Agent':'Road2030 admissions change monitor (6-hour interval)'},stream=True);r.raise_for_status();data=bytearray()
    for chunk in r.iter_content(65536):
        data.extend(chunk)
        if len(data)>25*1024*1024: raise ValueError('response too large')
    return bytes(data),r.url,r.headers.get('Content-Type','')
def check(item):
    name,url=item; prev=old.get('schools',{}).get(name,{})
    try:
        if 'viewer.html' in url and parse_qs(urlparse(url).query).get('file'): url=urljoin(url,parse_qs(urlparse(url).query)['file'][0])
        raw,final,ct=get(url)
        if raw.startswith(b'%PDF'): payload=raw
        else:
            soup=BeautifulSoup(raw,'html.parser')
            for t in soup(['script','style','noscript','iframe']):t.decompose()
            visible=' '.join(soup.stripped_strings)
            if len(visible)<100: raise ValueError('insufficient visible text')
            if re.search(r'접근이 차단|Access Denied|captcha|서비스 점검',visible,re.I):raise ValueError('blocked or maintenance')
            links=[]
            for a in soup.find_all('a',href=True):
                h=a['href']; label=' '.join(a.stripped_strings)
                if re.search(r'편입|모집요강|고사|합격|\.pdf',label+' '+h,re.I):links.append((label,h))
            payload=json.dumps([visible,links],ensure_ascii=False).encode()
        digest=hashlib.sha256(payload).hexdigest(); changed=bool(prev.get('hash') and prev['hash']!=digest)
        return name,{'url':sources[name],'hash':digest,'status':'changed' if changed else 'same' if prev.get('hash') else 'baseline','lastSuccess':now,'changedAt':now if changed else prev.get('changedAt'),'lastAttempt':now}
    except Exception as e:
        return name,{**prev,'url':sources[name],'status':'error','lastAttempt':now,'error':str(e)[:300]}
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex: results=dict(ex.map(check,sources.items()))
path.write_text(json.dumps({'checkedAt':now,'schools':results},ensure_ascii=False,indent=2)+'\n')
print({k:v['status'] for k,v in results.items()})

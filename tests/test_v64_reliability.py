import io,json,os,unittest,zipfile
from unittest.mock import patch
from oncall import repository as repo

def archive(items):
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w') as z:
        for k,v in items: z.writestr(k,v)
    return buf.getvalue()

def response(value):
    return {'done':True,'done_reason':'stop','message':{'content':json.dumps(value)}}

def finding(ref='R001'):
    return {'ref':ref,'severity':'high','reason':'Possible division by zero','fix':'Review divisor','replacement':None}

class ReliabilityTests(unittest.TestCase):
    def test_source_reference_and_schema(self):
        r,s=repo.scan(archive([('app.py','x=1/0\n')]))
        def send(url,headers,payload):
            self.assertIn('R001',payload['format']['properties']['findings']['items']['properties']['ref']['enum'])
            return response({'findings':[finding()]})
        repo.ai_review(r,s,mode='ollama',send=send,max_calls=1)
        self.assertEqual(r['ai']['findings'][0]['quote'],'x=1/0')
        self.assertEqual(r['ai']['findings'][0]['line'],1)
    def test_unknown_reference_rejected(self):
        r,s=repo.scan(archive([('app.py','x=1/0\n')]))
        repo.ai_review(r,s,mode='ollama',send=lambda *a:response({'findings':[finding('R999')]}),max_calls=1)
        self.assertEqual(r['ai']['status'],'PARTIAL_OR_FAILED'); self.assertFalse(r['ai']['findings'])
    def test_failed_window_does_not_stop_next(self):
        r,s=repo.scan(archive([('a.py','a=1/0\n'),('b.py','b=1/0\n')]))
        def send(url,headers,payload):
            if 'a.py' in payload['messages'][-1]['content']: return response({'findings':[finding('R999')]})
            return response({'findings':[finding()]})
        repo.ai_review(r,s,mode='ollama',send=send,max_calls=2)
        self.assertEqual(r['ai']['successful_windows'],1); self.assertEqual(len(r['ai']['failed_windows']),1)
        self.assertEqual(r['ai']['findings'][0]['path'],'b.py'); self.assertFalse(r['ai']['automatic_authority'])
    def test_docker_json_mode(self):
        r,s=repo.scan(archive([('app.py','x=1/0\n')]))
        def send(url,headers,payload):
            self.assertEqual(payload['response_format'],{'type':'json_object'})
            return {'choices':[{'finish_reason':'stop','message':{'content':json.dumps({'findings':[finding()]})}}]}
        repo.ai_review(r,s,mode='docker-model',send=send,max_calls=1)
        self.assertEqual(r['ai']['successful_windows'],1)
    def test_corrective_retry(self):
        r,s=repo.scan(archive([('app.py','x=1/0\n')]))
        count=[]
        def send(*a):
            count.append(1); return response({'findings':[finding('R999' if len(count)==1 else 'R001')]})
        repo.ai_review(r,s,mode='ollama',send=send,max_calls=1)
        self.assertEqual(len(count),2); self.assertEqual(r['ai']['successful_windows'],1)
    def test_fixture_label(self):
        r,_=repo.scan(archive([('demo/a.py','x=1/0'),('src/a.py','x=1/0')]))
        self.assertEqual({f['scope'] for f in r['findings']},{'demo_fixture','source_or_other'})

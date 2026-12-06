import io, json, os, tempfile, unittest, zipfile
from pathlib import Path
from unittest.mock import patch
from oncall import hackdays as h
from oncall import repository as repo

class HackDaysTests(unittest.TestCase):
    def test_olostep_consent_and_schema(self):
        with patch.dict(os.environ,{'OLOSTEP_API_KEY':'fake-test-key','AEGIS_OLOSTEP_CREDITS_CONFIRMED':'true'}):
            with self.assertRaises(ValueError): h.knowledge('public error',False)
            def send(url,data,headers):
                self.assertEqual(url,'https://api.olostep.com/v1/searches'); self.assertEqual(data['query'],'public error')
                return {'result':{'links':[{'url':'https://docs.python.org','title':'Python'},{'url':'javascript:bad'}]}}
            self.assertEqual(len(h.knowledge('public error',True,send=send)['references']),1)
    def test_no_secret_query(self):
        with patch.dict(os.environ,{'OLOSTEP_API_KEY':'fake-test-key','AEGIS_OLOSTEP_CREDITS_CONFIRMED':'true'}):
            with self.assertRaises(ValueError): h.knowledge('password="secret123"',True,send=lambda *x:self.fail())
    def test_kube_get_only(self):
        commands=[]
        def run(args):
            commands.append(args); return 0,json.dumps({'items':[{'metadata':{'name':'app'},'status':{'phase':'Running'},'spec':{'secret':'excluded'}}]})
        r=h.cluster('docker-desktop','aegis-demo',run=run)
        self.assertEqual(r['status'],'READ_ONLY_SNAPSHOT'); self.assertEqual(len(commands),3); self.assertTrue(all(x[4]=='get' for x in commands)); self.assertNotIn('secret',json.dumps(r['records']))
        with self.assertRaises(ValueError): h.cluster('--bad','default',run=run)
    def test_kube_partial(self):
        def run(args): return (1,'') if 'events' in args else (0,'{"items":[{"metadata":{"name":"test"}}]}')
        self.assertEqual(h.cluster('test','default',run=run)['status'],'PARTIAL')
    def test_n8n_minimal(self):
        with tempfile.TemporaryDirectory() as d,patch.object(h,'ROOT',Path(d)),patch.dict(os.environ,{'AEGIS_N8N_WEBHOOK':'https://example.org/webhook','AEGIS_N8N_TOKEN':'test'}):
            run=Path(d)/'runs'/'123456789abc'; run.mkdir(parents=True); (run/'incident.json').write_text(json.dumps({'status':'RESOLVED','secret':'not sent'}))
            def send(url,data,headers): self.assertEqual(set(data),{'event','incident_id','status'}); return {}
            with self.assertRaises(ValueError): h.notification('123456789abc',False,send=send)
            self.assertEqual(h.notification('123456789abc',True,send=send)['status'],'WEBHOOK_ACCEPTED')
    def test_full_audit_pages(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d)/'a.py').write_text('\n'.join('x = '+str(i) for i in range(95)))
            def send(*args): return {'done':True,'done_reason':'stop','message':{'content':'{"findings":[]}'}}
            r=h.full_audit(d,max_windows=2,send=send); self.assertEqual(r['eligible_windows'],4); self.assertEqual(r['next_offset'],2); self.assertEqual(r['status'],'PARTIAL_OR_BUDGET_LIMIT')
            r=h.full_audit(d,max_windows=4,send=send); self.assertEqual(r['status'],'ALL_ELIGIBLE_WINDOWS_REVIEWED'); self.assertEqual(len(r['successful_windows']),4)
    def test_full_audit_failed_window(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d)/'a.py').write_text('a=1'); (Path(d)/'b.py').write_text('b=2')
            def send(url,headers,data): return {'done':True,'done_reason':'stop','message':{'content':'{}' if 'a.py' in data['messages'][-1]['content'] else '{"findings":[]}'}}
            r=h.full_audit(d,max_windows=2,send=send); self.assertEqual(len(r['successful_windows']),1); self.assertEqual(len(r['failed_windows']),1)
    def test_semantic_approval_and_sandbox_flags(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); b=root/'b'; c=root/'c'; b.mkdir(); c.mkdir(); (b/'a.py').write_text('x=1'); (c/'a.py').write_text('x=2'); t=root/'contract.py'; t.write_text('pass')
            review=h.semantic(b,c,t); digest=review['approval_sha256']; calls=[]
            with self.assertRaises(ValueError): h.semantic(b,c,t,'wrong',run=lambda *x:self.fail())
            def run(args,timeout=0):
                if args[1]=='rm': return 0,''
                self.assertIn('--network',args); self.assertIn('none',args); self.assertIn('--read-only',args); self.assertIn('--pull',args); calls.append(args)
                return (1,'AEGIS_CONTRACT_FAIL\n') if len(calls)==1 else (0,'AEGIS_CONTRACT_PASS\n')
            self.assertEqual(h.semantic(b,c,t,digest,run=run)['status'],'CONTRACT_PASSED_REVIEW_ONLY')
            (c/'a.py').write_text('x=3')
            with self.assertRaises(ValueError): h.semantic(b,c,t,digest,run=run)
    def test_keploy_requires_consent(self):
        with patch.object(h, 'command') as run:
            with self.assertRaises(ValueError):
                h.keploy_replay('trusted command')

            run.assert_not_called()

    def test_keploy_regression_verification(self):
        cases = [
            (0, 9, 9, 0, True),
            (0, 9, 8, 1, False),
            (0, 0, 0, 0, False),
            (1, 9, 9, 0, False)
        ]

        for code, total, passed, failed, expected in cases:
            with self.subTest(case=(code, total, passed, failed)):
                output = (
                    'COMPLETE TESTRUN SUMMARY.\n'
                    f'Total tests: {total}\n'
                    f'Total test passed: {passed}\n'
                    f'Total test failed: {failed}\n'
                )

                with patch.object(
                    h, 'command', return_value=(code, output)
                ):
                    result = h.keploy_replay(
                        'trusted command', True
                    )
                    self.assertEqual(result['passed'], expected)

        with patch.object(h, 'command', return_value=(0, 'ok')):
            result = h.keploy_replay('trusted command', True)
            self.assertFalse(result['passed'])
    def test_gpu_guard_low_memory(self):
        with patch.dict(os.environ,{'AEGIS_GPU_GUARD':'true'}),patch.object(h.shutil,'which',return_value='nvidia-smi'),patch.object(h,'command',return_value=(0,'100')):
            with self.assertRaises(ValueError):
                with h.gpu_slot(): self.fail()
        with patch.dict(os.environ,{'AEGIS_GPU_GUARD':'false'}):
            with h.gpu_slot(): pass
    def test_mcp_rejects_traversal(self):
        from oncall.hackdays_mcp import incident_summary
        with self.assertRaises(ValueError): incident_summary('../../foo')

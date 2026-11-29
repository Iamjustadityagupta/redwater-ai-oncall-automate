import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from oncall.proposals import prepare, review_and_verify, validate_patch
from oncall.runner import verify_generated


class ProposalTests(unittest.TestCase):
    def proposal(self, evidence):
        return {'summary':'Default optional quantity','before':'item["quantity"]',
                'after':'item.get("quantity", 1)','evidence_ids':[evidence['records'][0]['id']]}

    def test_review_and_tampering(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)/'review'
            manifest = prepare({'records':[{'id':'LOG1','text':'KeyError quantity'}]},folder,self.proposal)
            with patch('oncall.proposals.verify_generated',return_value={'passed':True}) as runner:
                self.assertTrue(review_and_verify(folder,manifest['candidate_sha256'])['passed'])
                runner.assert_called_once()
            with self.assertRaises(ValueError):
                review_and_verify(folder,'wrong')
            candidate = folder/'candidate'/'app.py'
            candidate.write_text(candidate.read_text()+'\n# changed',encoding='utf-8')
            with self.assertRaises(ValueError):
                review_and_verify(folder,manifest['candidate_sha256'])

    def test_invalid_proposals(self):
        evidence = {'records':[{'id':'E1'}]}
        value = {'summary':'fix','before':'x=1','after':'x=2','evidence_ids':['E1']}
        for changes,source in [({'evidence_ids':['invented']},'x=1'),
                               ({'after':'x=1'},'x=1'),({},'x=1\nx=1')]:
            with self.assertRaises(ValueError):
                validate_patch(dict(value,**changes),source,evidence)
        with self.assertRaises(SyntaxError):
            validate_patch(dict(value,after='x=('),'x=1',evidence)

    def test_v64_compile_rejects_ast_only_candidate(self):
        value={'summary':'fix','before':'x=1','after':'return 1','evidence_ids':['E1']}
        with self.assertRaises(SyntaxError):
            validate_patch(value,'x=1',{'records':[{'id':'E1'}]})
    def test_no_docker_means_no_execution(self):
        with patch('oncall.runner.doctor',return_value={'docker_ready':False,'image_ready':False}), patch('oncall.runner._container_check') as run:
            result = verify_generated('raise Exception()','test','original')
            self.assertEqual(result['status'],'BLOCKED')
            run.assert_not_called()

    def test_baseline_failure_required(self):
        with patch('oncall.runner.doctor',return_value={'docker_ready':True,'image_ready':True}), patch('oncall.runner._container_check',return_value={'passed':True,'exit_code':0}) as run:
            self.assertEqual(verify_generated('candidate','test','original')['status'],'BLOCKED')
            self.assertEqual(run.call_count,1)

if __name__ == '__main__':
    unittest.main()

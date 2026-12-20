"""Offline contracts; synthetic vectors only inside temporary test directories."""
import json
import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, MagicMock
import rubric_embedding_dedup as ed

def feature(identifier, question='Q?'):
    return {'id':identifier,'name':'Name','question':question,
            'options':[{'value':'yes'},{'value':'no'}]}

class EmbeddingTests(unittest.TestCase):
    def test_release_text(self):
        self.assertEqual(ed.feature_text(feature('A')), 'Name: Q?  Values: yes, no')
        self.assertEqual(ed.feature_text({'name':'N','question':'Q','values':['x','y']}), 'N: Q  Values: x, y')

    def test_single_chain_average_sensitivity_centroid(self):
        ids=['A','B','C']
        vectors=[[math.cos(t),math.sin(t)] for t in (0,.4,.8)]
        single=ed.cluster_vectors(ids,vectors)
        self.assertEqual(single,[{'representative_id':'B','member_ids':ids}])
        self.assertEqual(len(ed.cluster_vectors(ids,vectors,'average')),2)
        self.assertEqual(single,ed.cluster_vectors(ids[::-1],vectors[::-1]))

    def test_centroid_tie_and_exact_threshold(self):
        self.assertEqual(ed.cluster_vectors(['Z','A'],[[1,0],[1,0]])[0]['representative_id'],'A')
        vectors=[[1,0],[.85,math.sqrt(1-.85**2)]]
        self.assertEqual(len(ed.cluster_vectors(['A','B'],vectors)),1)
        self.assertEqual(ed.cluster_vectors([],[]),[])

    def test_representative_uses_raw_centroid(self):
        vectors=[[100,0],[math.cos(.2),math.sin(.2)],[math.cos(.4),math.sin(.4)]]
        self.assertEqual(ed.cluster_vectors(['A','B','C'],vectors)[0]['representative_id'],'A')

    def test_missing_dependency_delegates_to_isolated_worker(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            config={'model_id':ed.MODEL_ID,'revision':'a'*40}
            (root/'embedding_config.json').write_text(json.dumps(config))
            with patch.object(ed,'load_encoder',side_effect=ModuleNotFoundError('torch')):
                with patch.object(ed,'run_isolated',return_value={'features':[]}) as isolated:
                    self.assertEqual(ed.deduplicate([feature('A')],root),{'features':[]})
                    isolated.assert_called_once()

    def test_pause_scopes_and_stops_before_encoding(self):
        with tempfile.TemporaryDirectory() as directory:
            base=Path(directory)
            root=base/'generation'/'rubric'/'embedding'
            root.mkdir(parents=True)
            self.assertFalse(ed.pause_requested(root))
            (root.parent/'pause.request').touch()
            self.assertTrue(ed.pause_requested(root))
            with patch.object(ed,'load_encoder',side_effect=AssertionError('must pause')):
                with self.assertRaises(InterruptedError):
                    ed.deduplicate([feature('A')],root)
            self.assertEqual(json.loads((root/'embedding_progress.json').read_text())['phase'],'paused')
            (root.parent/'pause.request').unlink()
            (root.parent.parent/'pause.request').touch()
            self.assertTrue(ed.pause_requested(root))

    def test_isolated_pause_terminates_only_worker(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)/'generation'/'rubric'/'embedding'
            root.mkdir(parents=True)
            (root.parent/'pause.request').touch()
            process=MagicMock()
            process.pid=12345
            process.poll.side_effect=[None,0]
            with patch('subprocess.Popen',return_value=process):
                with patch('subprocess.run') as terminate:
                    with self.assertRaises(InterruptedError):
                        ed.run_isolated([feature('A')],root)
                    import os
                    if os.name=='nt':
                        self.assertEqual(terminate.call_args.args[0],['taskkill','/PID','12345','/T','/F'])
            process.wait.assert_called_once()
            self.assertEqual(json.loads((root/'embedding_progress.json').read_text())['phase'],'paused')

    def test_invalid_vectors(self):
        for vector in ([0,0],[float('nan'),0],[float('inf'),0],[]):
            with self.assertRaises(ValueError):
                ed.normalize(vector)
        with self.assertRaises(ValueError):
            ed.cluster_vectors(['A','B'],[[1],[1,2]])

    def test_cache_resume_invalidation_and_corruption(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            config={'model_id':'codefuse-ai/F2LLM-4B','revision':'a'*40}
            (root/'embedding_config.json').write_text(json.dumps(config))
            rows=[feature('A'),feature('B')]
            with patch.object(ed,'load_encoder',return_value=lambda text:[1,0]) as loader:
                result=ed.deduplicate(rows,root)
                self.assertEqual(loader.call_count,1)
            self.assertEqual(len(result['features']),1)
            self.assertEqual(result['audit']['spec']['batch_size'],1)
            with patch.object(ed,'load_encoder',side_effect=AssertionError('must resume')):
                self.assertEqual(ed.deduplicate(rows,root),result)
            rows[1]['question']='Changed?'
            with patch.object(ed,'load_encoder',return_value=lambda text:[0,1]) as loader:
                changed=ed.deduplicate(rows,root)
                self.assertEqual(loader.call_count,1)
                self.assertEqual(len(changed['features']),2)
            checkpoint=Path(changed['audit']['checkpoints'][0]['checkpoint'])
            value=json.loads(checkpoint.read_text())
            value['vector']=[0,1]
            checkpoint.write_text(json.dumps(value))
            with self.assertRaises(ValueError):
                ed.deduplicate(rows,root)

    def test_no_download_without_pin(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            (root/'embedding_config.json').write_text(json.dumps({'model_id':'x','revision':'main'}))
            with self.assertRaises(ValueError):
                ed.deduplicate([feature('A')],root)


    def test_cuda_cache_separated_from_cpu(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            config={'model_id':ed.MODEL_ID,'revision':'a'*40}
            (root/'embedding_config.json').write_text(json.dumps(config))
            with patch.object(ed,'load_encoder',return_value=lambda text:[1,0]):
                cpu=ed.deduplicate([feature('A')],root)
            config.update(device='cuda:0',execution_mode='accelerate_full_disk_cuda')
            (root/'embedding_config.json').write_text(json.dumps(config))
            with patch.object(ed,'load_encoder',return_value=lambda text:[1,0]) as loader:
                gpu=ed.deduplicate([feature('A')],root)
                loader.assert_called_once()
            self.assertEqual(gpu['audit']['spec']['device'],'cuda:0')
            self.assertNotEqual(cpu['audit']['checkpoints'][0]['checkpoint'],gpu['audit']['checkpoints'][0]['checkpoint'])
            self.assertTrue(Path(cpu['audit']['checkpoints'][0]['checkpoint']).exists())
            with patch.object(ed,'load_encoder',side_effect=AssertionError('GPU cache must resume')):
                self.assertEqual(ed.deduplicate([feature('A')],root),gpu)

if __name__=='__main__':
    unittest.main()

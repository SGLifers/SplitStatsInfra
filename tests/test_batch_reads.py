import json
import unittest
from unittest.mock import Mock, patch

from splitstats.model import Problem
from splitstats.store import AwsStore, MemoryStore


class BatchReadTests(unittest.TestCase):
    def store(self):
        table = Mock(name='table')
        table.name = 'state'
        return AwsStore(table, 'archive', Mock()), table.meta.client

    def test_chunks_deduplicates_and_keeps_missing_rows_unknown(self):
        store, client = self.store()
        def response(RequestItems):
            request = RequestItems['state']
            self.assertTrue(request['ConsistentRead'])
            self.assertLessEqual(len(request['Keys']), 100)
            return {'Responses': {'state': [dict(k, data=json.dumps({'id': k['sk']}))
                    for k in request['Keys'] if k['sk'] != 'missing']}}
        client.batch_get_item.side_effect = response
        keys = [('players', str(n)) for n in range(205)] + [('players', 'missing')]
        values = store.get_many(keys + keys[:5])
        self.assertEqual(client.batch_get_item.call_count, 3)
        self.assertEqual(len(values), 206)
        self.assertEqual(values[('players', '204')], {'id': '204'})
        self.assertIsNone(values[('players', 'missing')])

    @patch('splitstats.store.time.sleep')
    def test_only_unprocessed_keys_retry(self, sleep):
        store, client = self.store()
        remaining = {'state': {'Keys': [{'pk': 'p', 'sk': 'b'}], 'ConsistentRead': True}}
        client.batch_get_item.side_effect = [
            {'Responses': {'state': [{'pk': 'p', 'sk': 'a', 'data': '{"v":1}'}]}, 'UnprocessedKeys': remaining},
            {'Responses': {'state': [{'pk': 'p', 'sk': 'b', 'data': '{"v":2}'}]}},
        ]
        values = store.get_many([('p', 'a'), ('p', 'b')])
        self.assertEqual(values, {('p', 'a'): {'v': 1}, ('p', 'b'): {'v': 2}})
        self.assertEqual(client.batch_get_item.call_args_list[1].kwargs['RequestItems'], remaining)
        sleep.assert_called_once()

    @patch('splitstats.store.time.sleep')
    def test_exhausted_read_never_silently_drops_unprocessed_profiles(self, sleep):
        store, client = self.store()
        client.batch_get_item.side_effect = lambda RequestItems: {'UnprocessedKeys': RequestItems}
        with self.assertRaises(Problem):
            store.get_many([('p', 'a')])
        self.assertEqual(client.batch_get_item.call_count, 6)

    def test_memory_reads_are_independent_copies_and_empty_batches_make_no_call(self):
        memory = MemoryStore()
        memory.put('p', 'a', {'v': []})
        memory.get_many([('p', 'a')])[('p', 'a')]['v'].append(1)
        self.assertEqual(memory.get('p', 'a'), {'v': []})
        store, client = self.store()
        self.assertEqual(store.get_many([]), {})
        client.batch_get_item.assert_not_called()

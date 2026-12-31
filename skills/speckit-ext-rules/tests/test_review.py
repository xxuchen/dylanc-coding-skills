"""用独立进程验证规则分流、分批审核和跨会话恢复。"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


CLI = Path(__file__).resolve().parents[1] / 'scripts' / 'rules.py'
sys.path.insert(0, str(CLI.parent))
import inventory
import rules as catalog


ANSWER = '逾期时保留预约，交由管理员处理'


def rule(number, kind='decision', *, key=None, risk='P1', module='预约管理'):
    triage = {'kind': kind, 'reason': '已核对当前入口与业务手册，手册未规定逾期处理方式'}
    result = {
        'id': f'BR-BOOK-{number:03}', 'module': module, 'title': f'预约入口 {number}',
        'scope': f'第 {number} 个入口', 'when': '超过预约时间', 'effect': '保留预约',
        'refs': ['booking.py#L1-L2'], 'case': '超过预约时间一分钟时核对预约状态',
        'status': 'unknown', 'triage': triage,
    }
    if kind == 'decision':
        key = key or f'D-{number}'
        result['question'] = f'{key} 类预约逾期后如何处理？'
        triage.update(key=key, risk=risk, impact='影响名额释放时间',
                      options=[ANSWER, '逾期后立即取消并释放名额'], evidence=['policy.md#L1'])
    elif kind == 'research':
        result['question'] = '需继续核实外部通知是否已启用'
    else:
        triage['reason'] = '预约入口和读取结果均已核实，未发现需要选择的业务口径'
    return result


class ReviewTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.code = self.root / 'booking.py'
        self.code.write_text('def expire():\n    return "hold"\n', encoding='utf-8')
        (self.root / 'policy.md').write_text('逾期处理流程待定。\n', encoding='utf-8')
        self.meta = self.root / 'docs/业务规则/.speckit-ext-rules'
        self.meta.mkdir(parents=True)

    def cli(self, *args, blocked=False):
        # 临时目录可位于 Git 仓库内，确保只扫描测试样本。
        env = dict(os.environ, PATH='', GIT_CEILING_DIRECTORIES=str(self.root.parent))
        proc = subprocess.run([sys.executable, '-B', str(CLI), *args, '--root', str(self.root)],
                              env=env, cwd=self.root, capture_output=True, encoding='utf-8', timeout=30)
        self.assertEqual(proc.returncode, 2 if blocked else 0, proc.stderr or proc.stdout)
        if not blocked:
            return json.loads(proc.stdout)

    def seed(self, *rules, blocked=False):
        plan = self.cli('plan')
        draft = {'ticket': plan['ticket'], 'reviewed': list(plan['files']), 'rules': rules}
        (self.meta / 'draft.json').write_text(json.dumps(draft), encoding='utf-8')
        self.cli('apply', '--batch', 'draft.json', '--no-link', blocked=blocked)

    def answer(self, card, blocked=False):
        return self.cli('review', 'answer', '--ticket', card['ticket'], '--text', ANSWER,
                        '--source', '用户本轮明确选择', blocked=blocked)

    def test_research_and_verified_never_enter_queue(self):
        self.seed(rule(1, 'verified'), rule(2, 'research', module='通知管理'))
        dashboard = self.cli('dashboard')
        self.assertEqual(dashboard['total'], 2)
        self.assertEqual(len(dashboard['modules']), 2)
        self.assertEqual(dashboard['pending'], 0)
        self.assertEqual(self.cli('plan')['research'], ['BR-BOOK-002'])
        self.assertEqual(self.cli('pending')['items'], [])
        self.assertIsNone(self.cli('review', 'start')['question'])
        for r in self.cli('show', '--id', 'BR-BOOK-001', '--id', 'BR-BOOK-002'):
            self.assertFalse(r.get('decisions'))

    def test_grouped_answer_is_once_only_and_risk_first(self):
        self.seed(rule(1, risk='P3'), rule(2, risk='P0'), rule(3, key='D-2', risk='P0'))
        self.assertEqual(self.cli('dashboard')['pending'], 2)
        self.assertEqual(len(self.cli('pending')['items']), 2)
        first = self.cli('review', 'start')
        self.assertEqual(first['question']['key'], 'D-2')
        self.assertCountEqual(first['question']['ids'], ['BR-BOOK-002', 'BR-BOOK-003'])
        second = self.answer(first)
        self.assertEqual(second['question']['key'], 'D-1')
        self.answer(first, blocked=True)
        records = self.cli('show', '--id', 'BR-BOOK-001', '--id', 'BR-BOOK-002', '--id', 'BR-BOOK-003')
        self.assertFalse(records[0].get('decisions'))
        for r in records[1:]:
            self.assertEqual(len(r['decisions']), 1)
            self.assertEqual(r['decisions'][0]['text'], ANSWER)
            self.assertEqual(r['decisions'][0]['source'], '用户本轮明确选择')
        self.assertEqual(self.cli('dashboard')['pending'], 1)
        self.assertIsNone(self.answer(second)['question'])
        self.assertIsNone(self.cli('review', 'next')['question'])
        self.cli('verify')

    def test_pause_resume_skip_and_revisit(self):
        self.seed(rule(1, risk='P0'), rule(2))
        first = self.cli('review', 'start')
        self.cli('review', 'pause', '--ticket', first['ticket'])
        resumed = self.cli('review', 'next')
        self.assertEqual(resumed['question']['key'], 'D-1')
        second = self.cli('review', 'skip', '--ticket', resumed['ticket'])
        self.assertEqual(second['question']['key'], 'D-2')
        self.assertEqual(self.cli('review', 'next')['question']['key'], 'D-2')
        self.assertIsNone(self.answer(second)['question'])
        dashboard = self.cli('dashboard')
        self.assertEqual((dashboard['pending'], dashboard['deferred']), (0, 1))
        self.assertFalse(self.cli('show', '--id', 'BR-BOOK-001')[0].get('decisions'))
        deferred = self.cli('review', 'deferred')
        self.assertEqual(deferred['question']['key'], 'D-1')
        self.answer(deferred)
        self.assertEqual(self.cli('dashboard')['deferred'], 0)

    def test_skip_again_does_not_starve_later_deferred_questions(self):
        self.seed(rule(1), rule(2))
        card = self.cli('review', 'start')
        for _ in range(2):
            card = self.cli('review', 'skip', '--ticket', card['ticket'])
        card = self.cli('review', 'deferred', '--size', '1')
        for key in ('D-1', 'D-2'):
            self.assertEqual(card['question']['key'], key)
            self.cli('review', 'skip', '--ticket', card['ticket'])
            card = self.cli('review', 'next')
        self.assertIsNone(card['question'])
        self.assertEqual(self.cli('dashboard')['deferred'], 2)
        self.assertEqual(self.cli('review', 'deferred')['question']['key'], 'D-1')

    def test_default_batch_limit_and_continuation(self):
        self.seed(*(rule(i) for i in range(1, 7)))
        self.assertEqual(self.cli('dashboard')['batches_of_five'], 2)
        for size in ('0', '6'):
            self.cli('review', 'start', '--size', size, blocked=True)
        card = self.cli('review', 'start')
        seen = set()
        for _ in range(5):
            seen.add(card['question']['key'])
            card = self.answer(card)
        self.assertIsNone(card['question'])
        self.assertEqual(len(seen), 5)
        self.assertNotIn(self.cli('review', 'next')['question']['key'], seen)

    def test_topic_keeps_unrelated_decisions_pending(self):
        self.seed(rule(1, risk='P0'), rule(2, module='场地维护'))
        card = self.cli('review', 'start', '--topic', '场地维护', '--size', '1')
        self.assertEqual(card['question']['key'], 'D-2')
        self.assertIsNone(self.answer(card)['question'])
        self.assertEqual(self.cli('dashboard')['pending'], 1)

    def test_conflicting_group_and_missing_evidence_block_save(self):
        bad = rule(2, key='D-1')
        bad['question'] = '另一种预约是否收取费用？'
        self.seed(rule(1), bad, blocked=True)
        bad = rule(2, key='D-1')
        bad['triage']['options'][1] = '延迟三天后释放名额'
        self.seed(rule(1), bad, blocked=True)
        bad = rule(1)
        del bad['triage']['evidence']
        self.seed(bad, blocked=True)
        self.assertFalse((self.meta / 'state.json').exists())

    def test_source_change_blocks_old_answer(self):
        self.seed(rule(1))
        card = self.cli('review', 'start')
        self.code.write_text('def expire():\n    return "cancel"\n', encoding='utf-8')
        self.answer(card, blocked=True)
        self.assertFalse(self.cli('show', '--id', 'BR-BOOK-001')[0].get('decisions'))

    def test_legacy_upgrade_preserves_approval_and_requires_classification(self):
        first, second = rule(1, 'verified'), rule(2)
        self.seed(first, second)
        path = self.meta / 'state.json'
        state = json.loads(path.read_bytes())['data']
        state.pop('review')
        state['schema'] = 1
        for r in state['rules'].values():
            r.pop('module')
            r.pop('triage')
        catalog.record_decision(state['rules'], first['id'], 'approve', ANSWER, '原始决定')
        legacy = json.dumps({'data': state, 'stamp': inventory.stamp(state)}).encode()
        path.write_bytes(legacy)
        report = self.meta.parent / 'RULES.generated.md'
        report.write_bytes(catalog.render(state))
        self.assertEqual(self.cli('dashboard')['unclassified'], 2)
        self.assertIsNone(self.cli('dashboard')['batches_of_five'])
        self.assertEqual(self.cli('plan')['triage_required'], [first['id'], second['id']])
        self.cli('review', 'start', blocked=True)
        self.seed(first, blocked=True)
        self.assertEqual(path.read_bytes(), legacy)
        self.seed(first, second)
        self.assertEqual(self.cli('dashboard')['pending'], 1)
        self.assertEqual(self.cli('show', '--id', first['id'])[0]['decisions'],
                         state['rules'][first['id']]['decisions'])
        content = report.read_text(encoding='utf-8')
        self.assertIn('[预约管理](#module-1)', content)
        self.assertIn('id="rule-BR-BOOK-001"', content)
        self.cli('verify')

    def test_refresh_preserves_only_unchanged_deferred_questions(self):
        r = rule(1)
        self.seed(r)
        first = self.cli('review', 'start')
        self.cli('review', 'skip', '--ticket', first['ticket'])
        r['module'] = '场地预约'
        self.seed(r)
        self.assertEqual(self.cli('dashboard')['deferred'], 1)
        r['triage']['options'][1] = '逾期一小时后取消并释放名额'
        self.seed(r)
        self.assertEqual(self.cli('dashboard')['pending'], 1)
        self.answer(first, blocked=True)
        self.answer(self.cli('review', 'next'))
        self.seed(r, blocked=True)
        self.assertEqual(self.cli('dashboard')['pending'], 0)

    def test_incremental_changes_include_indirect_and_reverse_links(self):
        rows = [rule(i, 'verified') for i in range(4)]
        for n, r in enumerate(rows):
            r['refs'] = [f'entry{n}.py#L1']
            if n:
                r['related'] = [rows[n-1]['id']]
        book = {r['id']: r for r in rows}
        a, b, c, d = book
        direct, impact = catalog.affected(book, {'entry0.py': 'M'})
        self.assertEqual(direct, {a})
        self.assertEqual(impact, {a, b, c, d})
        self.assertEqual(catalog.affected(book, {'entry3.py': 'M'}), ({d}, impact))
        draft = {'ticket': 't', 'patches': {a: {'status': 'unknown'},
                                           b: {'status': 'unknown', 'effect': '延长保留时限'}}}

        def apply():
            catalog.apply_batches([draft], dict(book), 't', {}, impact, False, direct,
                                  {'rules': book, 'limits': []})

        with self.assertRaisesRegex(ValueError, c):
            apply()
        draft['checked'] = [c, d]
        apply()

    def test_line_endings_do_not_hide_content_or_stage_changes(self):
        lf = inventory.file_stamp(b'x\ny\n')
        crlf = inventory.file_stamp(b'x\r\ny\r\n')
        self.assertTrue(inventory.equivalent(lf, crlf))
        self.assertFalse(inventory.equivalent(lf, inventory.file_stamp(b'x\nz\n')))
        self.assertFalse(inventory.equivalent(lf, inventory.file_stamp(b'x\r\ny\r\n', 'staged')))


if __name__ == '__main__':
    unittest.main()

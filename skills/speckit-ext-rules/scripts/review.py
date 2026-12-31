"""按业务模块汇总已核对的事实，按决策而非规则保存审核进度。"""
from __future__ import annotations

import re
from collections import Counter

from inventory import require, stamp

KINDS = {'verified': 'AI 已核实', 'research': 'AI 待补证', 'decision': '需决策'}
CARD_FIELDS = ('risk', 'impact', 'options')
MAX_BATCH = 5


def text(value, field):
    require(isinstance(value, str) and value.strip() and '\0' not in value, 'missing text: ' + field)
    return value.strip()


def validate(rule):
    i = rule['id']
    module = text(rule.get('module'), i + '.module')
    require(module == rule['module'] and '\n' not in module and '\r' not in module, i + ': invalid module')
    t = rule.get('triage')
    require(isinstance(t, dict) and t.get('kind') in KINDS, i + ': missing or invalid triage')
    text(t.get('reason'), i + '.triage.reason')
    require(isinstance(t.get('evidence', []), list), i + ': evidence must be an array')
    fields = {'kind', 'reason', 'evidence'}
    if t['kind'] == 'decision':
        fields.update(('key', *CARD_FIELDS))
        require(re.fullmatch(r'[\w.-]{1,100}', t.get('key', '')), i + ': invalid decision key')
        require(t.get('risk') in ('P0', 'P1', 'P2', 'P3'), i + ': invalid risk')
        text(rule.get('question'), i + '.question')
        text(t.get('impact'), i + '.impact')
        opts = t.get('options')
        require(isinstance(opts, list) and len(opts) >= 2 and
                len({text(o, 'option') for o in opts}) == len(opts), i + ': offer distinct alternatives')
        require(t.get('evidence'), i + ': show the evidence checked before asking')
        require(rule['status'] != 'match', i + ': matched rule cannot require a decision')
    require(set(t) <= fields, i + ': unexpected triage fields')


def cards(book):
    """同一问题的影响范围必须明确。选项有分歧时拒绝合并。"""
    result = {}
    keys = {}
    for i, r in sorted(book.items()):
        t = r.get('triage', {})
        if 'retired' in r or t.get('kind') != 'decision':
            continue
        key = t['key']
        spec = {k: t[k] for k in CARD_FIELDS}
        spec.update(key=key, question=r['question'])
        name = ' '.join(r['question'].split())
        require(keys.setdefault(name, key) == key, 'duplicate question under different keys: ' + key)
        card = result.setdefault(key, dict(spec, ids=[], modules=[], facts=[]))
        require(all(card[k] == v for k,v in spec.items()), 'inconsistent decision group: ' + key)
        card['ids'].append(i)
        if r['module'] not in card['modules']:
            card['modules'].append(r['module'])
        card['facts'].append(dict(id=i, module=r['module'], scope=r['scope'], when=r['when'],
                                  effect=r['effect'], refs=r['refs'], reason=t['reason'], evidence=t['evidence']))
    for card in result.values():
        # 仅移动证据行号、修改分类或重排风险不会使既有决定失效。
        card['subject'] = stamp([card['question'], card['options'], card['impact'],
                                 [[i, *(book[i].get(k) for k in ('scope','when','effect','expected'))]
                                  for i in card['ids']]])
        for i in card['ids']:
            history = book[i].get('decisions', [])
            if history and history[-1]['action'] == 'approve':
                require(history[-1].get('subject') != card['subject'],
                        i + ': already decided, reconcile the implementation without asking again')
    return dict(sorted(result.items(), key=lambda item: (item[1]['risk'], item[0])))


def matches(card, topic, book):
    return not topic or any(topic.casefold() in str(book[i].get(k, '')).casefold()
                            for i in card['ids'] for k in ('module','id','title','scope','when','effect','question'))


def dashboard(book, groups, progress):
    modules = {}
    counts = Counter()
    for r in book.values():
        if 'retired' in r:
            continue
        m = modules.setdefault(r.get('module', '待 AI 归类'), Counter())
        kind = r.get('triage', {}).get('kind', 'unclassified')
        m['total'] += 1
        m[kind] += 1
        counts[kind] += 1
    deferred = progress.get('deferred', {})
    for key, g in groups.items():
        for name in g['modules']:
            modules[name]['deferred' if key in deferred else 'pending'] += 1
    session = progress.get('session')
    if session:
        session = {k:session[k] for k in ('topic','paused','answered','skipped','total','from_deferred')}
        session['remaining'] = len(progress['session']['remaining'])
    pending = len(groups) - len(deferred)
    return dict(total=sum(counts.values()), verified=counts['verified'], research=counts['research'],
                unclassified=counts['unclassified'], decision_rules=counts['decision'],
                pending=pending, deferred=len(deferred),
                batches_of_five=None if counts['unclassified'] else (pending + MAX_BATCH - 1) // MAX_BATCH,
                modules=dict(sorted(modules.items())), session=session)


def reconcile(progress, groups):
    """更新后续审只保留题意和适用范围未变的断点。已答内容保存在规则的决定历史中。"""
    def unchanged(k, subject):
        return k in groups and groups[k]['subject'] == subject

    saved = {k: s for k,s in progress.get('deferred', {}).items() if unchanged(k,s)}
    state = {'deferred': saved}
    session = progress.get('session')
    if session:
        rest = [item for item in session['remaining'] if unchanged(item[0], item[1])]
        state['session'] = dict(session, remaining=rest,
                                total=session['answered'] + session['skipped'] + len(rest))
    return state


def listing(book, groups, progress, args):
    require(args.offset >= 0 and args.limit > 0, 'invalid pagination')
    items = [dict(key=k, ids=c['ids'], risk=c['risk'], modules=c['modules'], question=c['question'],
                  deferred=k in progress.get('deferred', {}))
             for k,c in groups.items() if matches(c, args.topic, book)]
    end = args.offset + args.limit
    return dict(total=len(items), items=items[args.offset:end], next_offset=end if end<len(items) else None)


def respond(book, progress):
    session = progress['session']
    remaining = session['remaining']
    question = cards(book)[remaining[0][0]] if remaining and not session['paused'] else None
    return dict(question=question, paused=session['paused'], batch_complete=not remaining,
                topic=session['topic'], answered=session['answered'], skipped=session['skipped'],
                remaining=len(remaining), batch_size=session['total'])


def advance(book, groups, progress, args, approve):
    """每次只出一道题。读取未答题不前移，批末须再次显式调用。"""
    session = progress.get('session')
    step = args.step or 'next'
    continuing = session and session['remaining']
    if step in ('start','next','deferred'):
        if continuing and step == 'next':
            require(not args.topic and args.size is None, 'resume the current batch without filters')
            session['paused'] = False
            return
        if continuing:
            require(session['paused'], 'pause or finish the current batch before switching')
        previous = session if step == 'next' and session else {}
        topic = args.topic or previous.get('topic', '')
        size = args.size if args.size is not None else previous.get('size', MAX_BATCH)
        require(1 <= size <= MAX_BATCH, 'batch size must be 1..5')
        deferred = step == 'deferred' or previous.get('from_deferred', False)
        # 回看时再次暂缓的题保留到下一次显式回看，避免一直占据本轮前五名。
        postponed = previous.get('postponed', [])
        batch = [[k,c['subject']] for k,c in groups.items()
                 if (k in progress['deferred']) == deferred and k not in postponed
                 and matches(c, topic, book)][:size]
        progress['session'] = dict(topic=topic, size=size, total=len(batch), from_deferred=deferred,
                                   answered=0, skipped=0, remaining=batch, paused=False, postponed=postponed)
        return
    require(continuing and not session['paused'], 'no active question; resume first')
    if step == 'pause':
        session['paused'] = True
        return
    key, subject = session['remaining'].pop(0)
    card = groups[key]
    require(card['subject'] == subject, 'question changed; refresh the review')
    if step == 'skip':
        progress['deferred'][key] = subject
        if session['from_deferred']:
            session['postponed'] = [*session['postponed'], key]
        session['skipped'] += 1
    else:
        require(step == 'answer', 'unknown review step')
        answer = text(args.text, 'answer')
        source = text(args.source, 'source')
        for i in card['ids']:
            approve(book, i, 'approve', answer, source, card)
        progress['deferred'].pop(key, None)
        session['answered'] += 1

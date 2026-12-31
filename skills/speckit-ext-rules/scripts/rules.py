#!/usr/bin/env python3
"""Transactional helper for speckit-ext-rules. Business inference belongs to Codex."""
from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from urllib.parse import quote

sys.dont_write_bytecode = True
from project_link import attach, source_bytes
from inventory import META, REPORT, SCHEMA, changed, digest, outdir, require, safe, scan, stamp
import review

ID = re.compile(r'[\w][\w.-]{0,99}')
REF = re.compile(r'(.+)#L([1-9]\d*)(?:-L?([1-9]\d*))?')
LABEL = {'match':'静态一致','conflict':'发现差异','unknown':'待核对'}
FIELDS = {'id','title','scope','when','effect','case','status','refs'}
OPTIONAL = {'expected','basis','question','related','module','triage'}
ALLOWED = {'ticket','reviewed','rules','checked','retire','limits','no_rules','restore','replace_limits','patches'}


def unique(pairs):
    obj = {}
    for k, v in pairs:
        require(k not in obj, 'duplicate JSON key: '+k)
        obj[k] = v
    return obj


def load(path):
    value = json.loads(path.read_text(encoding='utf-8-sig'), object_pairs_hook=unique)
    require(isinstance(value,dict), 'expected JSON object')
    return value


def real(value, label):
    require(isinstance(value,str) and bool(value.strip()) and '\x00' not in value, 'missing text: '+label)
    return value


def array(obj, key):
    items = obj.get(key,[])
    require(isinstance(items,list), key+' must be an array')
    return items


def ref_parts(ref):
    m = REF.fullmatch(real(ref,'reference'))
    require(m, 'expected path#Lstart-Lend: '+str(ref))
    name, start, end = m.groups()
    return name,int(start),int(end or start)


def refs(rule):
    return array(rule,'refs') + array(rule,'basis') + array(rule.get('triage',{}),'evidence')


def active(rule):
    return 'retired' not in rule


def approved(rule):
    history = rule.get('decisions',[])
    return history[-1]['text'] if history and history[-1]['action']=='approve' else None


def connected(book, ids):
    """沿双向关联查全 AI 要核对的规则，不扩大人工待决范围。"""
    graph = {i:set() for i,r in book.items() if active(r)}
    for i,r in book.items():
        if not active(r):
            continue
        for j in r.get('related', []):
            if j in graph:
                graph[i].add(j)
                graph[j].add(i)
    result = ids.intersection(graph)
    todo = list(result)
    while todo:
        more = graph[todo.pop()] - result
        result.update(more)
        todo.extend(more)
    return result


def affected(book, diff):
    direct = {i for i,r in book.items() if active(r)
              and any(ref_parts(p)[0] in diff for p in refs(r))}
    return direct, connected(book, direct)


def implementation(ref):
    """Reject obvious references and test fixtures as the sole evidence of behavior."""
    name = ref_parts(ref)[0]
    parts = name.casefold().split('/')
    leaf = parts[-1]
    if set(parts[:-1]) & {'specs', 'test', 'tests', '__tests__', 'fixtures', 'testdata',
                          'mocks', 'mock', 'examples', '.specify', '.agents', '.codex'}:
        return False
    if leaf.endswith(('.md', '.mdx', '.rst', '.txt', '.adoc', '.feature', '.ipynb')):
        return False
    if re.search(r'(^test_|[._-](test|spec)s?\.|^readme(?:\.|$))', leaf):
        return False
    if re.search(r'Tests?\.(java|kt|cs|scala)$', name):
        return False
    return True


def keep_history(r, previous, files, root):
    """Retain a former comparison separately when its source is removed or superseded."""
    if not previous:
        return
    if previous.get('past_basis'):
        r['past_basis'] = list(previous['past_basis'])
    if not previous.get('basis'):
        return
    old = {k: previous[k] for k in ('expected', 'basis')}
    if all(r.get(k) == v for k, v in old.items()):
        for ref in old['basis']:
            path, _, end = ref_parts(ref)
            if path not in files or end > len(safe(root, path).read_bytes().splitlines()):
                for k in old:
                    r.pop(k, None)
                r.update(status='unknown', question='旧依据已失效，按当前实现记录，待核实适用口径。')
                break
        else:
            return
    if not r.get('past_basis') or r['past_basis'][-1] != old:
        r.setdefault('past_basis', []).append(old)


def validate_rule(r, book, files, root, memo, classified=True):
    i = r['id']
    require(isinstance(i,str) and ID.fullmatch(i), 'invalid ID: '+str(i))
    if classified:
        review.validate(r)
    for k in FIELDS-{'refs'}:
        real(r.get(k),i+'.'+k)
    require(r['status'] in LABEL and array(r,'refs'),i+': status or refs missing')
    require(any(implementation(ref) for ref in r['refs']), i+': current implementation evidence required')
    for k in ('expected','question'):
        if k in r:
            real(r[k],i+'.'+k)
    require(bool(r.get('expected')) == bool(array(r,'basis')), i+': expected and basis must appear together')
    if r['status'] != 'unknown':
        require(r.get('expected') or approved(r), i+': comparison needs approved expectation')
    if r['status'] == 'conflict':
        real(r.get('question'),i+'.question')
    if approved(r) and r.get('expected') and r['expected'] != approved(r):
        require(r['status'] != 'match', i+': differing manual and documented expectations need review')
    for j in array(r,'related'):
        require(j in book and j != i, i+': unresolved related ID '+str(j))
    for ref in refs(r):
        path,a,b = ref_parts(ref)
        require(path in files, i+': missing evidence '+path)
        if path not in memo:
            data = source_bytes(path, safe(root,path).read_bytes())
            require(digest(data) == files[path].partition('~')[0].partition(':')[0], 'changed during validation: '+path)
            memo[path] = len(data.splitlines())
        require(1<=a<=b<=memo[path], i+': invalid lines '+ref)


def esc(s):
    return (str(s).replace('&','&amp;').replace('<','&lt;').replace('>','&gt;')
            .replace('\n',' ').replace('\r',' ').replace('|','&#124;')
            .replace('[','&#91;').replace(']','&#93;').replace('`','&#96;'))


def render(state):
    book = state['rules']
    current = state.get('code_first', False)
    grouped = state['schema'] >= 2
    def links(items):
        vals = []
        for p in items:
            name,a,b = ref_parts(p)
            url = '../'*len(state['out'].split('/')) + quote(name,safe='/') + f'#L{a}' + (f'-L{b}' if b!=a else '')
            vals.append(f'[{esc(p)}]({url})')
        return ' · '.join(vals)
    def level(r):
        if not active(r):
            return '实现已移除，保留历史'
        if approved(r):
            return '人工确认'
        if r.get('expected'):
            return '有已批准依据'
        return '候选'
    lines = ['# 业务规则索引','','仅作静态分析，未实测。自动生成，请在原业务文档维护正式口径，或按编号明确确认。','',
             '| 编号 | 范围 | 规则 | 依据 | 核对 |','|---|---|---|---|---|']
    if current:
        lines[2] = '按当前实现静态提取，未实测。历史基线、原则和人工决定仅供对照。开发前回查代码，目标以本次明确需求为准。'
        lines[4] = '| 编号 | 范围 | 规则 | 参考资料 | 核对 |'
    entries = sorted(book.items())
    if grouped:
        groups = review.cards(book)
        overview = review.dashboard(book, groups, state['review'])
        entries.sort(key=lambda pair: (not active(pair[1]), pair[1].get('module','')))
        lines = ['# 业务规则索引','',
                 f"**待决策 {overview['pending']} 题**，按每批最多五题共 {overview['batches_of_five']} 批。暂缓 {overview['deferred']} 题。",
                 '', f"共 {overview['total']} 条规则。AI 已核实 {overview['verified']} 条，待补证 {overview['research']} 条，"
                 f"{overview['decision_rules']} 条涉及业务取舍。",
                 '', '仅静态核对。历史基线、原则和人工决定仅供对照。AI 核实不代表人工批准或测试通过。跨模块问题在各模块展示，全局只计一次。',
                 '', '| 业务模块 | 规则 | AI 已核实 | AI 待补证 | 待决策问题 | 暂缓问题 |',
                 '|---|---:|---:|---:|---:|---:|']
        anchors = {}
        for n,(name,m) in enumerate(overview['modules'].items(),1):
            anchors[name] = 'module-'+str(n)
            lines.append(f"| [{esc(name)}](#module-{n}) | {m['total']} | {m['verified']} | {m['research']} | {m['pending']} | {m['deferred']} |")
        lines.extend(['','## 业务决策',''])
        if not overview['pending']:
            lines.append('当前没有待决题。' + ('可单独回看暂缓题。' if overview['deferred'] else ''))
        pending = [g for k,g in groups.items() if k not in state['review']['deferred']]
        for g in pending[:review.MAX_BATCH]:
            lines.append(f"- {g['risk']} · {esc(g['key'])}　{esc(g['question'])}　" +
                         '、'.join(f'[{i}](#rule-{i})' for i in g['ids']))
        if len(pending) > review.MAX_BATCH:
            lines.append('这里只列前五题。可按模块查看待决事项，或从上次停下的题目继续。')
    last = object()
    anchor = None
    for i,r in entries:
        if grouped:
            module = r['module'] if active(r) else None
            if last != module:
                if anchor:
                    lines.extend(['','</details>'])
                last = module
                anchor = anchors[module] if module else 'retired'
                lines.extend(['',f'<a id="{anchor}"></a>', '## '+esc(module or '历史规则'), '',
                              '<details><summary>展开本模块规则</summary>', '',
                              '| 编号 | 范围 | 规则 | 参考资料 | 核对 | 分流 |','|---|---|---|---|---|---|'])
        tag = LABEL[r['status']] if active(r) else '需复核'
        if grouped and active(r) and r['status']=='unknown':
            tag = '暂无比对结论'
        route = review.KINDS[r['triage']['kind']] if grouped and active(r) else '已退役'
        if grouped and active(r) and r['triage'].get('key') in state['review']['deferred']:
            route = '已暂缓'
        lines.append(f"| [{i}](#rule-{i}) | {esc(r['scope'])} | {esc(r['title'])} | {level(r)} | {tag} |" +
                     (f" {route} |" if grouped else ''))
    if grouped and entries:
        lines.extend(['','</details>'])
    lines.extend(['','## 覆盖边界',''])
    lines.extend('- '+esc(x) for x in state['limits'])
    if state.get('no_rules'):
        lines.append('- '+esc(state['no_rules']))
    lines.append('- 范围限纳入清单的可读文件。依赖、忽略文件、外部配置及线上数据等需另核。')
    detail_module = None
    for i,r in entries:
        if grouped:
            name = r['module'] if active(r) else '历史规则'
            if name != detail_module:
                if detail_module:
                    lines.extend(['','</details>'])
                detail_module = name
                lines.extend(['',f'<details><summary>{esc(name)} · 实现及证据</summary>',''])
        lines.extend(['',f'<a id="rule-{i}"></a>',f"## {i}　{esc(r['title'])}",''])
        if not active(r):
            lines.append('- 历史记录，原证据可能已失效。'+esc(r['retired']))
        elif grouped:
            triage = r['triage']
            lines.append(f"- 业务模块　{esc(r['module'])} · {review.KINDS[triage['kind']]}　{esc(triage['reason'])}")
            if triage.get('evidence'):
                lines.append('- 交叉核对　'+links(triage['evidence']))
        lines.append('- 范围及条件　'+esc(r['scope'])+' / '+esc(r['when']))
        facts = ['- 实现行为　'+esc(r['effect']),
                 '- 实现证据　'+(links(r['refs']) if active(r) else esc(', '.join(r['refs']))),
                 '- 核对场景　'+esc(r['case'])]
        if current:
            lines.extend(facts)
        if r.get('expected'):
            lines.append(('- 参考口径　' if current else '- 文档口径　')+esc(r['expected'])+'　'+(links(r['basis']) if active(r) else esc(', '.join(r['basis']))))
        for d in r.get('decisions',[]):
            label = '人工确认' if d['action']=='approve' else '撤回人工确认'
            lines.append(f"- {label}　{d['date']}　{esc(d['text'])}　（{esc(d['source'])}）")
        if not current:
            lines.extend(facts)
        for prior in r.get('past_basis', []):
            lines.append('- 历史口径（仅供参考）　'+esc(prior['expected'])+'　'+esc(', '.join(prior['basis'])))
        if r.get('related'):
            lines.append('- 关联规则　'+', '.join(r['related']))
        if r.get('question'):
            label = '- 待核对　'
            if grouped and active(r):
                label = '- 业务取舍　' if r['triage']['kind']=='decision' else '- AI 复核说明　'
            lines.append(label+esc(r['question']))
    if detail_module:
        lines.extend(['','</details>'])
    return ('\n'.join(lines)+'\n').encode('utf-8')


def put(path, data):
    if path.exists() and path.read_bytes() == data:
        return
    fd,tmp = tempfile.mkstemp(dir=path.parent, prefix='.rules-',suffix='.tmp')
    try:
        with os.fdopen(fd,'wb') as h:
            h.write(data)
            h.flush()
            os.fsync(h.fileno())
        os.replace(tmp,path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def read_state(root, out):
    meta = safe(root,out+'/'+META+'/state.json')
    report = safe(root,out+'/'+REPORT)
    if not meta.exists():
        require(not report.exists(),'report without state: recover matching state or use a separate --out')
        return None
    old = load(meta)
    require('stamp' in old and old['stamp']==stamp(old.get('data')), 'state damaged or edited; restore previous copy')
    state = old['data']
    require(state['schema'] in (1, SCHEMA) and state['out']==out,'state version/output mismatch')
    if report.exists():
        raw = report.read_bytes().replace(b'\r\n',b'\n')
        require(raw==render(state),'report edited or inconsistent; preserve changes and restore matched pair before writing')
    return state


def commit_local(root, out, old, new, snap):
    # Re-check snapshot and previous revision while holding an exclusive project-local lock.
    meta = safe(root,out+'/'+META)
    meta.mkdir(parents=True,exist_ok=True)
    lock = safe(root,out+'/'+META+'/writing.lock')
    with lock.open('xb'):
        pass
    try:
        require(read_state(root,out)==old, 'concurrent edit: run plan again')
        require(scan(root,out)==snap, 'project changed while working: run plan again')
        raw = json.dumps({'stamp':stamp(new),'data':new},ensure_ascii=False,sort_keys=True,indent=1).encode('utf-8')+b'\n'
        dest = safe(root,out+'/'+REPORT)
        statefile = safe(root,out+'/'+META+'/state.json')
        previous = statefile.read_bytes() if statefile.exists() else None
        put(statefile,raw)
        try:
            put(dest,render(new))
        except BaseException:
            if previous is None:
                statefile.unlink(missing_ok=True)
            else:
                put(statefile,previous)
            raise
    finally:
        lock.unlink(missing_ok=True)


def apply_batches(batches, book, ticket, work, impacted, full, direct, old):
    covered, touched, limits = set(),set(),[]
    no_rules = None
    replace_limits = False
    def touch(i):
        require(isinstance(i,str) and ID.fullmatch(i) and i not in touched, 'duplicate/invalid ID: '+str(i))
        touched.add(i)
    for b in batches:
        require(b.get('ticket')==ticket,'stale ticket; rerun plan and check differences')
        require(set(b)<=ALLOWED,'unexpected batch field: '+str(set(b)-ALLOWED))
        for path in array(b,'reviewed'):
            real(path,'reviewed path')
            hit = {n for n in work if n.startswith(path)} if path.endswith('/') else ({path} if path in work else set())
            require(hit,'not in plan: '+path)
            covered.update(hit)
        for i in array(b,'checked'):
            touch(i)
            require(i in book and active(book[i]) and i not in direct and not full, 'provide refreshed rule: '+i)
        # Field-level updates avoid copying unchanged evidence and human decisions.
        patches = b.get('patches',{})
        require(isinstance(patches,dict),'patches must map IDs to field changes')
        for i,delta in patches.items():
            touch(i)
            require(not full and i in book and active(book[i]), 'patch requires active incremental record: '+i)
            require(isinstance(delta,dict) and 'status' in delta and set(delta) <= (FIELDS|OPTIONAL)-{'id'},
                    'patch must supply status and editable fields only: '+i)
            updated = dict(book[i])
            for k,v in delta.items():
                if v is None:
                    require(k in OPTIONAL, 'cannot remove required field: '+k)
                    updated.pop(k,None)
                else:
                    updated[k] = v
            book[i]=updated
        restoring = set(array(b,'restore'))
        for r in array(b,'rules'):
            require(isinstance(r,dict) and FIELDS<=set(r)<=FIELDS|OPTIONAL, 'bad rule fields: '+str(list(r) if isinstance(r,dict) else ''))
            i = r['id']
            touch(i)
            if i in book and not active(book[i]):
                require(i in restoring, 'retired ID requires explicit restore: '+i)
                restoring.remove(i)
            if i in book and book[i].get('decisions'):
                r['decisions'] = book[i]['decisions']
            book[i] = r
        require(not restoring, 'unused restore IDs: '+str(restoring))
        retire = b.get('retire',{})
        require(isinstance(retire,dict),'retire must map IDs to reasons')
        for i,reason in retire.items():
            touch(i)
            require(i in book and active(book[i]),'unknown or retired ID: '+i)
            book[i] = dict(book[i],retired=real(reason,'retire reason'))
        if 'replace_limits' in b:
            require(b['replace_limits'] is True and 'limits' in b, 'replace_limits requires true and limits')
            replace_limits=True
        limits.extend(real(x,'limit') for x in array(b,'limits'))
        if 'no_rules' in b:
            no_rules=real(b['no_rules'],'no_rules')
    missing = sorted(set(work)-covered)
    require(not missing, f'unreviewed files ({len(missing)}): {missing[:8]}')
    if not full:
        previous = old['rules']
        changed_ids = {i for i in touched if i not in previous or
                       any(previous[i].get(k)!=book[i].get(k) for k in ('scope','when','effect','expected','retired'))}
        impacted = impacted | connected(previous, changed_ids) | connected(book, changed_ids)
    require(impacted<=touched,'unresolved IDs: '+str(sorted(impacted-touched)))
    require(any(active(r) for r in book.values()) != bool(no_rules), 'no_rules required only for empty active catalog')
    if not full and not replace_limits:
        limits=old['limits']+limits
    return sorted(set(limits)),no_rules


def record_decision(book, i, action, text, source, card=None):
    r = dict(book[i])
    require(action in ('approve','withdraw'), 'explicit action required')
    require(action!='withdraw' or approved(r),'no manual approval to withdraw')
    require(action!='approve' or approved(r)!=text or card is not None,'identical approval exists')
    event = {'action':action, 'text':real(text,'decision'), 'source':real(source,'source'),
             'date':datetime.date.today().isoformat(), 'prior':stamp(r)}
    if card:
        event.update({k:card[k] for k in ('key','subject','ids','question')})
    r['decisions'] = r.get('decisions',[])+[event]
    r['status'] = 'unknown'
    if 'triage' in r:
        r.pop('question', None)
        r['triage'] = {'kind':'research', 'reason':'按最新人工决定复核实现和场景。',
                       'evidence':r['triage'].get('evidence',[])}
    else:
        r['question'] = '按最新人工决定复核实现与场景。'
    book[i] = r


def run(a):
    root=Path(a.root).resolve(strict=True)
    require(root.is_dir(),'invalid root')
    out=outdir(root,a.out)
    old=read_state(root,out)
    book=dict(old['rules']) if old else {}
    require(a.command=='review' or a.step is None, 'unexpected review step')
    if a.command in ('dashboard','pending'):
        require(old, 'no baseline')
        groups = review.cards(book)
        progress = old.get('review', {})
        overview = review.dashboard(book, groups, progress)
        result = overview if a.command=='dashboard' else review.listing(book, groups, progress, a)
        if overview['unclassified']:
            result['notice'] = '旧记录尚未分流。先由 AI 归类核实，不能据此判定没有待决问题。'
        return result
    if a.command=='show':
        require(old,'no baseline')
        if a.id:
            require(all(i in book for i in a.id),'unknown rule')
            return [book[i] for i in a.id]
        return {i:r['title'] for i,r in sorted(book.items())
                if review.matches({'ids':[i]}, a.topic, book)}
    snap=scan(root,out)
    files=snap['files']
    diff=changed(old['snapshot']['files'] if old else {},files)
    upgrade=bool(old and not old.get('code_first'))
    full=not old or upgrade or a.mode=='full' or old['snapshot']['source']!=snap['source']
    mode='full' if full else 'incremental'
    work=({k:'R' for k in files} | diff) if full else diff
    direct,impact=affected(book,diff)
    if full:
        direct=impact={i for i,r in book.items() if active(r)}
    ticket=stamp([old,snap,out,mode])
    report=safe(root,out+'/'+REPORT)
    info={'out':out,'mode':mode,'ticket':ticket,'source':snap['source'],'revision':snap['revision'],
          'inventory':len(files),'excluded':snap['excluded'],'work':len(work),'direct':sorted(direct),
          'related':sorted(impact-direct),'report':report.is_file(),'total_rules':len(book)}
    if upgrade:
        info['upgrade']='0.2.0 requires a one-time code-first review of the previous catalog'
    if old and old['schema']==1:
        info['triage_required'] = sorted(i for i,r in book.items() if active(r))
    if a.command=='plan':
        info['research'] = sorted(i for i,r in book.items() if active(r) and r.get('triage',{}).get('kind')=='research')
        paths=sorted(work)
        require(a.offset>=0 and 0<a.limit<=2000,'invalid pagination')
        end=a.offset+a.limit
        return dict(info,files={k:work[k] for k in paths[a.offset:end]},next_offset=end if end<len(paths) else None)
    memo={}
    if a.command=='verify':
        require(old and report.is_file(),'missing state or report')
        require(not diff and not full,'pending changes: rerun plan')
        for r in book.values():
            if active(r):
                validate_rule(r,book,files,root,memo,old['schema']>=2)
        if old['schema']>=2:
            require(review.reconcile(old['review'], review.cards(book)) == old['review'], 'invalid review progress')
        return dict(info,result='references and snapshot OK; static only')
    if a.command=='review':
        require(old and old['schema']>=2, 'AI classification required before review; use plan and apply')
        require(not diff and not full and report.is_file(), 'refresh changed evidence before review')
        if a.step in ('pause','skip','answer'):
            require(a.ticket==stamp(['review', old]), 'stale review ticket; resume and compare the question')
        groups = review.cards(book)
        progress = review.reconcile(old['review'], groups)
        review.advance(book, groups, progress, a, record_decision)
        new = dict(old, rules=book, review=progress)
        result = review.respond(book, progress)
        if new != old:
            commit_local(root,out,old,new,snap)
        return dict(result, ticket=stamp(['review', new]))
    if a.command=='decide':
        require(old and not diff and not full,'refresh baseline before decisions')
        require(a.ticket==ticket,'stale decision; compare current wording')
        require(len(a.id)==1 and a.id[0] in book and active(book[a.id[0]]),'choose one active ID')
        i=a.id[0]
        record_decision(book, i, a.action, a.text, a.source)
        limits,no_rules=old['limits'],old.get('no_rules')
    else:
        if old and not work and not full and not a.batch:
            if not report.exists():
                commit_local(root,out,old,old,snap)
                return {'result':'report regenerated','out':out}
            return {'result':'unchanged','out':out}
        require(a.batch,'pass --batch draft.json (repeat for multiple batches)')
        require(files or old,'empty initial inventory, check root')
        batches=[]
        for name in a.batch:
            require(re.fullmatch(r'draft[-.\w]*\.json',name), 'use draft*.json in output metadata directory')
            batches.append(load(safe(root,out+'/'+META+'/'+name)))
        limits,no_rules=apply_batches(batches,book,ticket,work,impact,full,direct,old)
    schema = old['schema'] if a.command=='decide' else SCHEMA
    for i,r in book.items():
        if active(r):
            if a.command=='apply' and old and r is not old['rules'].get(i):
                keep_history(r,old['rules'].get(i),files,root)
            validate_rule(r,book,files,root,memo,schema>=2)
    new={'schema':schema,'code_first':True,'out':out,'snapshot':snap,'rules':book,'limits':limits,'no_rules':no_rules}
    if schema>=2:
        new['review'] = review.reconcile(old.get('review', {}) if old else {}, review.cards(book))
    if new==old and report.is_file():
        return {'result':'unchanged','out':out}
    commit_local(root,out,old,new,snap)
    return {'result':'saved','out':out,'rules':len(book),'active':sum(active(r) for r in book.values()),
            'manual':sum(bool(approved(r)) for r in book.values()),'files_covered':len(work)}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('command',choices=['plan','show','apply','verify','decide','dashboard','pending','review'])
    p.add_argument('step', nargs='?', choices=['start','next','pause','skip','answer','deferred'])
    p.add_argument('--topic', help='module, ID or business keyword')
    p.add_argument('--size', type=int, help='review questions per batch (1..5)')
    p.add_argument('--root',default='.')
    p.add_argument('--out',help='library relative to root, using /')
    p.add_argument('--mode',choices=['auto','full','incremental'],default='auto')
    p.add_argument('--id',action='append',default=[])
    p.add_argument('--batch',action='append',default=[])
    p.add_argument('--offset',type=int,default=0)
    p.add_argument('--limit',type=int)
    p.add_argument('--action',choices=['approve','withdraw'])
    p.add_argument('--text')
    p.add_argument('--source')
    p.add_argument('--ticket')
    p.add_argument('--no-link', action='store_true', help='apply without updating project instructions')
    a=p.parse_args()
    if a.limit is None:
        a.limit = 5 if a.command == 'pending' else 100
    try:
        result=run(a)
        if a.command=='apply' and not a.no_link:
            try:
                result['link']=attach(Path(a.root).resolve(strict=True),result['out'],safe)
            except (ValueError, OSError) as exc:
                result['link']={'status':'blocked','reason':str(exc)}
        print(json.dumps(result,ensure_ascii=False,indent=2))
    except (ValueError,OSError,KeyError,TypeError) as e:
        print('BLOCKED: '+str(e),file=sys.stderr)
        return 2
    return 0


if __name__=='__main__':
    for stream in (sys.stdout,sys.stderr):
        if hasattr(stream,'reconfigure'):
            stream.reconfigure(encoding='utf-8')
    raise SystemExit(main())

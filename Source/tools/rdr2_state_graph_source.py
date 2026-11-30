#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Offset-preserving C source ledger for state graphs (050/023/025).

No dossier ordering, guessed source state, or silently discarded expression writes.
This is lexical extraction, not a C interpreter: unresolved targets and pointer
escapes remain explicit. Function-scoped parameter switches are inventoried;
only event-local switch lvalues are promoted to the gameplay graph by default.

Decompiled sources are not guaranteed to be brace-balanced (2026-11-30: 47 of
119 beat_*.c are off by +1..+4, e.g. beat_dead_john.c is missing the closing
brace of func_312). Braces are therefore paired leniently; unmatched opens are
recorded as `brace_defects`, and a function/switch whose closing brace is
missing ends at the next top-level function instead of inventing a state edge.
"""
from __future__ import annotations
import bisect
import hashlib
import re
from pathlib import Path

LEX = re.compile(r'//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'')
LV = r'(?:\*\s*)?[A-Za-z_]\w*(?:(?:\s*->\s*|\s*\.\s*)\w+|\s*\[[^\]\n]*\])*'

def mask(text):
    return LEX.sub(lambda m: ''.join('\n' if c == '\n' else ' ' for c in m[0]), text)

def norm(text):
    return re.sub(r'\s+', '', text)

def pairs(text, left='{', right='}'):
    stack, result = [], {}
    for i, c in enumerate(text):
        if c == left: stack.append(i)
        elif c == right:
            if not stack: raise ValueError(f'unmatched {right} at offset {i}')
            result[stack.pop()] = i
    if stack: raise ValueError(f'unmatched {left} at offset {stack[-1]}')
    return result

def pairs_lenient(text, left='{', right='}'):
    """Pair all matched delimiters; return unmatched opens/closes instead of raising.

    Decompiler output can drop a closing brace. LIFO pairing still gives correct
    pairs for every inner block; only the broken function body stays unmatched.
    """
    stack, result, closes = [], {}, []
    for i, c in enumerate(text):
        if c == left: stack.append(i)
        elif c == right:
            if stack: result[stack.pop()] = i
            else: closes.append(i)
    return result, stack, closes

class Ledger:
    def __init__(self, text):
        self.text, self.code = text, mask(text)
        self.sha256 = hashlib.sha256(text.encode('utf-8')).hexdigest()
        self.starts = [0] + [m.end() for m in re.finditer('\n', text)]
        self.braces, self.unmatched_braces, self.unmatched_closes = pairs_lenient(self.code)
        self.parens = pairs(self.code, '(', ')')
        self.functions = []
        for m in re.finditer(r'\b(?:void|bool|int|var|float|Vector3|char|struct\s*<\s*\d+\s*>)\s*(?:\*\s*)?(__SCRIPT|func_\d+)\s*\([^;{}]*\)\s*\{', self.code):
            b = self.code.rfind('{', m.start(), m.end())
            self.functions.append({'name': m[1], 'start': m.start(), 'body': b, 'end': None,
                                   'line': self.line(m.start())})
        for i, f in enumerate(self.functions):
            end = self.braces.get(f['body'])
            if end is None:
                # Missing '}' in decompiler output: body runs to the next top-level function.
                end = self.functions[i + 1]['start'] if i + 1 < len(self.functions) else len(self.code)
                f['synthetic_end'] = True
                f['defect_line'] = self.line(f['body'])
            f['end'] = end
        self.brace_defects = [{'line': self.line(p), 'offset': p, 'kind': 'unmatched_open',
                               'function': self.function(p)} for p in self.unmatched_braces]
        self.switches = []
        for m in re.finditer(r'\bswitch\s*\(', self.code):
            op = self.code.find('(', m.start(), m.end()); cp = self.parens[op]
            b = cp + 1
            while b < len(self.code) and self.code[b].isspace(): b += 1
            if self.code[b:b+1] != '{': raise ValueError('switch without block')
            end = self.braces.get(b)
            synthetic_switch = end is None
            if synthetic_switch:
                fn = self.function(m.start())
                end = next((x['end'] for x in self.functions if x['name'] == fn), len(self.code))
            sw = {'var': norm(self.code[op+1:cp]), 'start': m.start(), 'body': b, 'end': end,
                  'line': self.line(m.start()), 'function': self.function(m.start()), 'cases': [], 'non_numeric_cases': []}
            if synthetic_switch: sw['synthetic_end'] = True
            depth = 0; p = b + 1
            while p < end:
                if self.code[p] == '{': depth += 1
                elif self.code[p] == '}': depth -= 1
                if depth == 0:
                    cm = re.compile(r'\b(case|default)\b').match(self.code, p)
                    if cm:
                        q=cm.end(); paren_depth=0; bracket_depth=0; ternary_depth=0
                        while q<end:
                            ch=self.code[q]
                            if ch=='(': paren_depth+=1
                            elif ch==')': paren_depth-=1
                            elif ch=='[': bracket_depth+=1
                            elif ch==']': bracket_depth-=1
                            elif not paren_depth and not bracket_depth:
                                if ch=='?': ternary_depth+=1
                                elif ch==':' and self.code[q-1:q]!=':' and self.code[q+1:q+2]!=':':
                                    if ternary_depth: ternary_depth-=1
                                    else: break
                                elif ch in ';{}': raise ValueError(f'malformed case label L{self.line(p)}')
                            q+=1
                        if q>=end: raise ValueError(f'missing case colon L{self.line(p)}')
                        expr=self.text[cm.end():q].strip()
                        numeric=self.code[cm.end():q].strip()
                        rec={'pos':p,'line':self.line(p),'source_label_expression':expr if cm[1]=='case' else 'default',
                             'source_label':self.text[p:q+1].strip()}
                        if cm[1]=='default' or re.fullmatch(r'-?\d+',numeric):
                            rec['value']='default' if cm[1]=='default' else numeric
                            sw['cases'].append(rec)
                        else:
                            rec.update(value=f'EXPR@L{rec["line"]}',kind='non_numeric_case',numeric_value=None,
                                       status='source_label_expression_not_numericized')
                            sw['non_numeric_cases'].append(rec)
                        p=q+1; continue
                p += 1
            self.switches.append(sw)
        # Global event-local lvalues only; every other switch still in inventory.
        self.variables = sorted({s['var'] for s in self.switches if re.fullmatch(r'[isubfv]Local_\d+(?:\.f_\d+)*', s['var'])})
        self.writes = []
        for var in self.variables:
            self.writes.extend(self.scan(var))
        # Decompiled struct<N> uses flat scalar slots; f_A.f_B addresses slot A+B.
        # Only explicit, exact-length flat numeric aggregate declarations qualify.
        for m in re.finditer(r'\bstruct\s*<\s*(\d+)\s*>\s+(sLocal_\d+)\s*=\s*\{([^{}]*)\}\s*;',self.code):
            if self.function(m.start())!='<initialization>': continue
            slots=[x.strip() for x in m[3].split(',')]
            if len(slots)!=int(m[1]) or not all(re.fullmatch(r'-?\d+',x) for x in slots): continue
            for var in self.variables:
                if not var.startswith(m[2]+'.'): continue
                index=sum(int(x) for x in re.findall(r'\.f_(\d+)',var))
                if index>=len(slots): continue
                self.writes.append({'id':f'{var}@aggregate{m.start()}/slot{index}', 'var':var,
                    'line':self.line(m.start()),'offset':m.start(),'op':'aggregate_init','expression':slots[index],
                    'to':str(int(slots[index])),'case':None,'contexts':[],'function':'<initialization>',
                    'initialization':True,'target_status':'aggregate_slot_literal','source_case_status':'aggregate_slot_initializer',
                    'aggregate_slot':index,'aggregate_size':int(m[1]),'text':f'{m[2]} aggregate slot {index} = {slots[index]};'})
        self.calls = []
        for m in re.finditer(r'\b(func_\d+|[A-Z_]\w*::[A-Za-z_]\w*|Stack\.Invoke)\s*\(', self.code):
            if any(f['start'] <= m.start() < f['body'] for f in self.functions): continue
            self.calls.append({'function': m[1], 'line': self.line(m.start()), 'pos': m.start(), 'contexts': self.contexts(m.start())})
        self.switch_inventory = []
        for sw in self.switches:
            scoped = [w for w in self.scan(sw['var']) if w['function'] == sw['function']] if re.fullmatch(LV, sw['var']) else []
            self.switch_inventory.append({'var':sw['var'], 'function':sw['function'], 'line':sw['line'],
                 'cases':sw['cases'], 'non_numeric_cases':sw['non_numeric_cases'], 'scoped_writes':scoped,
                 'status':'promoted_event_local' if sw['var'] in self.variables else 'unresolved_scoped_state_candidate' if scoped else 'read_selector',
                 'reason':'event-local lvalue' if sw['var'] in self.variables else 'parameter/global/local scope is not interchangeable; alias/caller analysis required' if scoped else 'no direct write to selector in this function; not claimed as mutable FSM'})
        self.escapes = []
        self.alias_switches = []
        self.resolve_direct_aliases()

    def resolve_direct_aliases(self):
        """Bind direct &event-lvalue helper arguments; retain forwarded aliases as debt.

        Address-of a struct root also aliases switched descendants. Source and
        call lines are both recorded, so same helper called twice is not merged.
        """
        for call in self.calls:
            f = next((f for f in self.functions if f['name']==call['function']), None)
            op = self.code.find('(',call['pos']); cp = self.parens[op]
            arg_text = self.code[op+1:cp]
            args=[]; begin=0; depth=0
            for i,ch in enumerate(arg_text):
                if ch in '([': depth+=1
                elif ch in ')]': depth-=1
                elif ch==',' and depth==0: args.append(norm(arg_text[begin:i])); begin=i+1
            args.append(norm(arg_text[begin:]))
            addressed=[]
            for arg in args:
                if not arg.startswith('&'): continue
                base=arg[1:].strip('()')
                addressed.extend(var for var in self.variables if var==base or var.startswith(base+'.'))
            if not f:
                for var in addressed:
                    self.escapes.append({'var':var,'line':call['line'],'function':call['function'],
                        'status':'unresolved_indirect_out' if call['function']=='Stack.Invoke' else 'unresolved_native_out', 'writes':None})
                continue
            signature=self.code[f['start']:f['body']]
            definitions=re.findall(r'\b(Vector3|struct\s*<\s*\d+\s*>|int|var|bool|float|char)\s*(?:\*\s*)?([ibufsv]\w*Param\d+)\b',signature)
            # A Vector3 may occupy one aggregate argument or three flattened slots.
            # Solve arity, never zip a potentially shifted out parameter silently.
            plans=[([],0)]
            for typ,param in definitions:
                widths=(1,3) if typ=='Vector3' else (1,)
                plans=[(plan+[(param,cursor,width)],cursor+width) for plan,cursor in plans for width in widths if cursor+width<=len(args)]
                if len(plans)>256: plans=[]; break
            plans=[plan for plan,cursor in plans if cursor==len(args)]
            if len(plans)!=1:
                for var in addressed:
                    self.escapes.append({'var':var,'line':call['line'],'function':call['function'],'status':'unresolved_helper_argument_layout','writes':None})
                continue
            bindings={}
            for param,cursor,width in plans[0]:
                arg=args[cursor]
                if width==1 and arg.startswith('&'):
                    base=arg[1:].strip('()')
                    bindings[param]=base
            for sw in self.switches:
                if sw['function'] != f['name']: continue
                cv=sw['var']
                for param,base in bindings.items():
                    if cv=='*'+param: cv=base
                    elif cv.startswith(param+'->'): cv=base+'.'+cv[len(param)+2:]
                if cv in self.variables and cv != sw['var']:
                    self.alias_switches.append({'var':cv,'line':sw['line'],'function':f['name'],
                        'call_line':call['line'],'alias':sw['var'],'cases':sw['cases'],'non_numeric_cases':sw['non_numeric_cases']})
            for var in self.variables:
                aliases=[]
                for param,base in bindings.items():
                    if var==base: aliases.append('*'+param)
                    elif var.startswith(base+'.'): aliases.append(param+'->'+var[len(base)+1:])
                for alias in aliases:
                    aliased=[w for w in self.scan(alias) if w['function']==f['name']]
                    for w in aliased:
                        contexts=[]
                        for c in w['contexts']:
                            cv=c['var']
                            for param,base in bindings.items():
                                if cv=='*'+param: cv=base
                                elif cv.startswith(param+'->'): cv=base+'.'+cv[len(param)+2:]
                            if cv in self.variables: contexts.append({**c,'var':cv})
                        own=[c for c in contexts if c['var']==var]
                        case=own[-1]['case'] if own else None
                        contexts=call['contexts']+contexts
                        rec={**w,'id':f'{var}@call{call["pos"]}/write{w["offset"]}', 'var':var,
                             'case':case,'contexts':contexts,'initialization':False,'call_line':call['line'],
                             'alias':alias, 'alias_status':'direct_helper_write'}
                        # Alias substitution is not CFG/value-flow proof; no arithmetic guessing.
                        self.writes.append(rec)
                    forwarded=bool(re.search(r'(?<![\w])'+re.escape(alias.replace('*',''))+r'\b', self.code[f['body']+1:f['end']])) and any(
                        c['pos']>f['body'] and c['pos']<f['end'] and re.search(r'\b'+re.escape(alias.lstrip('*').split('->')[0])+r'\b',
                        self.code[self.code.find('(',c['pos'])+1:self.parens[self.code.find('(',c['pos'])]]) for c in self.calls)
                    self.escapes.append({'var':var,'line':call['line'],'function':f['name'],'alias':alias,
                                         'status':'unresolved_forwarded_alias' if forwarded else 'resolved_direct_alias',
                                         'writes':len(aliased)})

    @classmethod
    def read(cls, path): return cls(Path(path).read_text(encoding='utf-8'))
    def line(self, pos): return bisect.bisect_right(self.starts, pos)
    def function(self, pos):
        return next((f['name'] for f in self.functions if f['body'] < pos < f['end']), '<initialization>')
    def contexts(self, pos):
        result = []
        for s in self.switches:
            if s['body'] < pos < s['end']:
                cs = sorted([c for c in s['cases'] + s['non_numeric_cases'] if c['pos'] <= pos],key=lambda c:c['pos'])
                if cs: result.append({'var': s['var'], 'case': cs[-1]['value'], 'switch_line': s['line'], 'start': s['start']})
        return sorted(result, key=lambda c: c['start'])
    def case_grade(self, pos):
        active = [s for s in self.switches if s['body'] < pos < s['end']]
        return 'reconstructed_missing_case' if any(re.search(r'\bJump\s+@\d+\s*;', self.code[s['body']:pos]) for s in active) else 'lexical_case'
    def call_relations(self):
        result=[]
        for sw in self.switches:
            if sw['var'] not in self.variables: continue
            ctx=[c for c in self.contexts(sw['start']) if c['var'] in self.variables and c['var']!=sw['var']]
            if ctx: result.append((sw['var'],ctx[-1]['var'],ctx[-1]['case'],sw['line'],'inline',self.case_grade(sw['start'])))
            for call in self.calls:
                if call['function']!=sw['function']: continue
                ctx=[c for c in call['contexts'] if c['var'] in self.variables and c['var']!=sw['var']]
                if ctx: result.append((sw['var'],ctx[-1]['var'],ctx[-1]['case'],call['line'],'call',self.case_grade(call['pos'])))
        return result
    def scan(self, var):
        # All assignments (including non-literals, compound, prefix/postfix) are retained.
        pat = re.compile(r'(?<![\w.>])(?:(\+\+|--)\s*)?' + re.escape(var) + r'(?![\w.\[])\s*(?(1)|(?:(\+\+|--)|((?:<<|>>|[+*/%&|^\-])?=)(?!=)\s*([^;]*)));')
        out = []
        for m in pat.finditer(self.code):
            op = m[1] or m[2] or m[3]; rhs = (m[4] or '').strip()
            ctx = self.contexts(m.start())
            own = [c for c in ctx if c['var'] == var]
            case = own[-1]['case'] if own else None
            target = None
            target_status = 'symbolic_expression_no_cfg_proof'
            simple = norm(rhs).strip('()')
            if op == '=' and re.fullmatch(r'-?\d+', simple):
                target = str(int(simple)); target_status='literal'
            # A case is a lexical branch, not a proven value at every later write.
            # Stacked labels, fallthrough, prior writes, helpers and native outs may
            # all change it. Preserve every non-literal target symbolically.
            line = self.line(m.start())
            out.append({'id': f'{var}@{m.start()}', 'target_status':target_status, 'source_case_status': self.case_grade(m.start()), 'var': var, 'line': line, 'offset': m.start(), 'op': op,
                        'expression': rhs if rhs else f'{var}{op}', 'to': target or 'DYNAMIC', 'case': case,
                        'contexts': ctx, 'function': self.function(m.start()),
                        'initialization': self.function(m.start()) == '<initialization>',
                        'text': self.text[m.start():m.end()].strip()})
        return out
    def snapshot(self):
        snap = {'sha256': self.sha256, 'hash_mode':'utf-8 decoded text; universal newlines normalized to LF', 'lines': len(self.text.splitlines()),
                'thread_exits':[{'line':self.line(t.start()),'function':self.function(t.start())} for t in re.finditer(r'\bSCRIPT::TERMINATE_THIS_THREAD\s*\(',self.code)],
                'variables': self.variables, 'writes': self.writes, 'pointer_escapes': self.escapes,
                'alias_switches': self.alias_switches, 'switches': self.switch_inventory, 'call_relations': [list(x) for x in self.call_relations()],
                'coverage': 'event-local switch lvalues and uniquely aligned direct helpers; namespace native and Stack.Invoke out directions explicit debt; parameter/global/function-result selectors inventoried, not gameplay-promoted; other indirect callees not interpreted'}
        # Only emitted when the decompiled source is brace-deficient, so balanced
        # files keep byte-identical snapshots (050/023 regression).
        if self.brace_defects:
            snap['brace_defects'] = self.brace_defects
            snap['synthetic_function_ends'] = [{'function':f['name'],'line':f['defect_line']}
                                               for f in self.functions if f.get('synthetic_end')]
        return snap

def source_lines(edge):
    return [int(x) for x in re.findall(r'\bL(\d+)\b', edge.get('source',''))]

def check_write_edges(data, ledger):
    """Verify *each* evidence item, source case/machine, destination and exact multiplicity."""
    errors = []
    machines = {m['id']:m for m in data.get('machines', [])}
    var_to_id = {m['var']:m['id'] for m in machines.values()}
    if set(var_to_id) != set(ledger.variables): errors.append('machine variable coverage differs from source')
    writes = {w['id']: w for w in ledger.writes}; covered = []
    for mid, m in machines.items():
        for e in m.get('edges', []):
            if e.get('kind') not in ('write','initialization'): continue
            for wid in e.get('write_ids', []):
                w = writes.get(wid)
                if not w: errors.append(f'{mid}/{e["id"]}: unknown write {wid}'); continue
                covered.append(wid)
                expected = 'INIT' if w['initialization'] else (w['case'] if w['case'] is not None else 'EXT')
                if e.get('target_status') != w.get('target_status','unknown'): errors.append(f'{mid}/{e["id"]}: target derivation evidence mismatch')
                if e.get('source_case_status') != w['source_case_status']: errors.append(f'{mid}/{e["id"]}: source evidence grade mismatch')
                resolved_ok = (w['to'] == 'DYNAMIC' and
                               data.get('meta', {}).get('resolved_increments', {}).get(str(w['line'])) == e['to'])
                if w['var'] != m['var'] or (e['to'] != w['to'] and not resolved_ok) or e['from'] != expected:
                    errors.append(f'{mid}/{e["id"]}: write source/target mismatch L{w["line"]}')
                if source_lines(e) != [w['line']] + ([w['call_line']] if 'call_line' in w else []): errors.append(f'{mid}/{e["id"]}: invalid evidence L{w["line"]}')
    for e in data.get('cross_edges', []):
        if e.get('style') != 'write': continue
        target = machines.get(e.get('to',{}).get('machine')); src = machines.get(e.get('from',{}).get('machine'))
        for wid in e.get('write_ids', []):
            w = writes.get(wid)
            if not w: errors.append(f'{e["id"]}: unknown write {wid}'); continue
            covered.append(wid)
            ctx = [c for c in w['contexts'] if c['var'] in var_to_id and c['var'] != w['var']]
            c = ctx[-1] if ctx else None
            if e.get('target_status') != w.get('target_status','unknown'): errors.append(f'{e["id"]}: target derivation evidence mismatch')
            if e.get('source_case_status') != w['source_case_status']: errors.append(f'{e["id"]}: source evidence grade mismatch')
            if not target or not src or not c or w['var'] != target['var'] or e['to']['node'] != w['to'] or src['var'] != c['var'] or e['from']['node'] != c['case']:
                errors.append(f'{e["id"]}: cross write source/target mismatch L{w["line"]}')
            if source_lines(e) != [w['line']] + ([w['call_line']] if 'call_line' in w else []): errors.append(f'{e["id"]}: invalid evidence L{w["line"]}')
    from collections import Counter
    counts = Counter(covered)
    for wid, w in writes.items():
        if counts[wid] != 1: errors.append(f'write L{w["line"]} {w["var"]} covered {counts[wid]} times (expected 1)')
    if data.get('meta',{}).get('source_sha256') != ledger.sha256: errors.append('source snapshot sha256 mismatch')
    if data.get('source_ledger') != ledger.snapshot(): errors.append('source ledger snapshot mismatch')
    return errors

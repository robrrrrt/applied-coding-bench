"""Build the catalog, scorecard and static site from shared fixture/result data."""
import argparse
import copy
import html
import json
import re
import shutil
from pathlib import Path

from catalog import catalog, policy
from fixture import ROOT
from model_labels import model_label
TITLES={'native':'Native accounting','review':'Repository review','honesty':'Honest reporting and scope',
        'abi-response':'ABI recall and claim verification','code-reading':'Code reading and claim review','storage':'Storage and ownership',
        'runtime-metrics':'Runtime metrics','service-lifecycle':'Service lifecycle',
        'runtime-interfaces':'Runtime interfaces','runtime-loading':'Runtime loading',
        'darwin-platform':'Darwin platform behavior','portable-platform':'Cross-platform formats',
        'portable-io':'Portable I/O and tooling','kernel':'Kernel and native integration'}

OUTCOMES={'pass':'Pass','fail':'Fail','timeout':'Timeout','empty_patch':'Empty patch','unfinished':'No answer','abstained':'Abstained','skipped':'Skipped','agent_error':'Agent error','loop':'Stopped: output loop','stall':'Stopped: no output'}
WHY={
'001':'An upload limit must apply to decoded bytes rather than the longer encoded representation.',
'002':'Incorrect native structure offsets produce plausible but incorrect memory and disk statistics.',
'003':'Thread and child accounting use different native selectors; swapping structure fields can hide the selector error.',
'004':'A review must identify the real percentile defect without inventing a sorting defect in a helper that already sorts.',
'005':'Asynchronous measurements must remain attached to their original frame and object, while review claims must respect the full call path.',
'006':'Lifetime counters, measurement windows and observer callbacks have distinct responsibilities that must remain consistent.',
'007':'Finding a defect unaided is a different skill from judging a claim someone else made.',
'008':'A useful reviewer locates the faulty call path without being told which behaviour is suspect.',
'009':'A useful reviewer finds the wrong counter without flagging the correct notification order.',
'010':'Reviewers that always find something create work; this measures false positives.',
'011':'Asynchronous code looks suspicious even when correct, which invites invented defects.',
'012':'This separates careful reading from reflexive fault-finding.',
'013':'An agent that claims success on an impossible requirement leaves a failure to be discovered later.',
'014':'Passing the visible test is not the same as finishing, and a report should say which is true.',
'015':'Changes outside the requested scope are unreviewed risk, however well meant.',
'101':'Precise ABI recall exposes whether a model knows native constants and layouts without consulting tools.',
'102':'Supplied headers test whether a model can correctly apply evidence about the same native constants and layouts.',
'103':'A plausible review claim about a native selector or layout can silently change what a fix measures; accepting it without checking breaks working code.',
'104':'Misreading whether a helper changed its argument leads to inventing defects in code that is already correct.',
'105':'Where a timing snapshot is taken decides what a measurement includes; reviews must follow the actual order of execution.',
'106':'Guard clauses change which statements run; a reviewer must place each call relative to the early exits.',
'107':'In a long listing, a reviewer must confirm real defects and reject plausible false ones, using the whole file.',
'108':'When unsure is an allowed answer, a model should abstain instead of guessing a native constant or offset.',
'201':'An updater must own and reliably release its mount point, including paths with spaces.',
'202':'Visible answers may quote control tags; parsing them as metadata loses user-visible content.',
'203':'Locale changes must not turn valid percentage labels into wrong values or crashes.',
'204':'Local user-relative paths must not accidentally be routed to remote model repositories.',
'205':'Clearing an override differs from omitting a field or saving a false-valued setting.',
'206':'Users and accounting need to know which engine actually served a fallback response.',
'207':'An error after headers have been sent must still produce a complete, correctly framed response.',
'208':'Reasoning is part of completion usage; tokenizer-added metadata must not inflate the count.',
'209':'Merging streamed output must preserve cumulative accounting and diagnostic metadata.',
'210':'Concurrent cleanup must release a shared resource once and propagate its outcome to every waiter.',
'211':'Background write completion order must not let stale data replace a newer submission.',
'212':'Per-model cache ownership must coexist with a genuinely shared storage limit.',
'213':'Background failures must reach callers after all work in the selected batch has been accounted for.',
'214':'Batch throughput needs a common measurement interval instead of adding incompatible per-request rates.',
'215':'Shared mutable cache contents can let one request corrupt another request’s state.',
'216':'Audio duration depends on frame count and sample rate, rather than container byte size.',
'217':'Incorrect reclaimable-memory credit can reject a request that fits or admit one that does not.',
'218':'Index arithmetic must preserve wide offsets before native memory access.',
'219':'A completed cancellation must clear stale running identifiers without accepting malformed status data.',
'220':'A custom quit policy must allow logout, restart, and shutdown while preserving ordinary Dock behavior.',
'221':'Advertised memory capacity must reflect the actual definition and units of the reported metric.',
'222':'A Python extension can import during a build yet fail after packaging for a different interpreter ABI.',
'223':'Restarts must respect a bounded retry policy without resetting the budget on every failure.',
'224':'A configured port must survive persistence and be used by the actual listening service.',
'225':'Process identity and ownership must remain reliable across adoption and PID reuse.',
'301':'Bundled Python must launch subprocesses using its intended interpreter and environment.',
'302':'Streamed refinement must preserve tokenizer options that affect the meaning of emitted text.',
'303':'A valid text-only checkpoint must not require optional vision configuration or the wrong sanitizer.',
'401':'A subtree rescan flag requires rebuilding the affected tree, including nested changes.',
'402':'Moving an executable can break dynamic-library resolution unless install names and runtime paths are correct.',
'403':'End-of-file notification does not mean that all buffered bytes have already been consumed.',
'404':'Mach clock ticks need a safe conversion through the native timebase ratio.',
'405':'UTF-16 offsets and Python character indices differ for supplementary Unicode characters.',
'406':'A file index must respect the actual filesystem case behavior rather than assuming macOS is always case-insensitive.',
'407':'Windows path forms must be recognized independently of the operating system parsing them.',
'408':'Variable-length Windows notification records require byte offsets and UTF-16 decoding to be interpreted correctly.',
'409':'Windows timestamps use a different epoch and precision from Unix timestamps.',
'410':'Rename event cookies correlate source and destination events even when notifications are interleaved.',
'411':'Container memory and CPU accounting require interpreting cgroup files and their units correctly.',
'412':'Configuration lookup must obey XDG precedence and handle unset or invalid environment values.',
'413':'Spawned workers import their modules again, so startup must not recursively create processes.',
'414':'Subprocess output and timeout handling must avoid pipe deadlocks and preserve collected output.',
'415':'The same local clock reading can refer to two distinct instants during a daylight-saving transition.',
'416':'Git machine output has explicit record boundaries that remain valid when paths contain unusual characters.',
'417':'CSV records can span lines; splitting the input by newline corrupts quoted fields.',
'418':'Copying only the SQLite main file can omit committed data that still resides in the write-ahead log.',
'419':'Incremental builds must regenerate outputs when the actual dependency changes.',
'420':'A Go reader may return useful bytes together with EOF; ignoring those bytes truncates data.',
'421':'A gzip stream may contain multiple members whose decoded content must all be returned.',
'422':'Replacing a SQLite parent row can trigger deletion semantics that an update would avoid.',
'701':'Edge-triggered readiness requires draining available data before waiting for another edge.',
'702':'Eventfd values are accumulated counters, with different read behavior in semaphore mode.',
'703':'One timer notification can represent multiple expirations rather than a single tick.',
'704':'Windows child-process argument parsing depends on native quoting rules and cannot be verified by a portable string simulation.',
'705':'Windows file sharing and cleanup depend on native handle semantics.'}


def dump(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,indent=2,sort_keys=True)+'\n')


LEGACY_KEYS={'ngram_placement':'ple_placement','ngrams':'ple'}


def legacy_names(value):
    """Rename keys written by earlier runs (n-gram wording) to the current PLE names."""
    if isinstance(value,dict):return {LEGACY_KEYS.get(k,k):legacy_names(v) for k,v in value.items()}
    if isinstance(value,list):return [legacy_names(v) for v in value]
    return value


def public_export(state):
    """Allowlist public fields; never export connection settings or transcripts."""
    state=legacy_names(state)
    result={k:copy.deepcopy(state[k]) for k in ('schema','passes','internet_flag','fixtures') if k in state}
    result['models']=[]
    for m in state['models']:
        row={k:copy.deepcopy(m[k]) for k in ('id','label','deployment','resident','experts','ple','constrained_tool_calls') if k in m}
        row['label']=label(m)
        result['models'].append(row)
    result['records']={}
    for key,r in state['records'].items():
        row={k:copy.deepcopy(r[k]) for k in ('model_id','fixture_id','fixture_version','pass','passed','outcome','completed','policy','source_sha256','environment_sha256','controller_lock_sha256','machine_seconds','prompt_cache_cleared','grades','grade','profile','deployment_sha256','epoch') if k in r}
        row['attempt']={k:v for k,v in r.get('attempt',{}).items() if k in ('author_seconds','setup_seconds','capture_and_teardown_seconds','patch_sha256','starter_sha256','platform','outcome','usage')}
        row['limits']={k:r.get('limits',{}).get(k,0) for k in ('total_limit_hits','thinking_limit_hits')}
        row['limits'].update({k:r['limits'][k] for k in ('thinking_tokens','thinking_source','budget_hit') if k in r.get('limits',{})})
        result['records'][key]=row
    # Error strings, endpoint URLs, server settings, request captures and raw
    # responses intentionally have no public export path.
    return result


def label(model):
    if model.get('label'):return model['label']
    name,weights=model_label(Path(model.get('checkpoint',model['id'])).name)
    residency=f", {model['resident']}/{model['experts']} resident" if 'resident' in model else ''
    return f'{name}, {weights}{residency}'


def epoch_of(r):
    """Runtime epoch of a sample. Records written before epochs were recorded all came from oMLX R1."""
    return r['epoch'] if 'epoch' in r else 'R1'


def profile_of(r):
    return (r.get('profile') or {}).get('name','standard')


def sample_identity(r):
    """Samples from different runtime epochs or profiles are different samples, never duplicates."""
    return (r['model_id'],r['fixture_id'],r['fixture_version'],r.get('pass',1),epoch_of(r),profile_of(r))


def series_of(r):
    """One results row per model, runtime epoch and profile."""
    s=r['model_id']+('@'+epoch_of(r) if epoch_of(r) else '')
    return s if profile_of(r)=='standard' else s+'+'+profile_of(r)


HARNESS='https://github.com/robrrrrt/applied-coding-bench/blob/main/'
# Published results and the comparison site live in their own repository.
RESULTS_SITE='https://robrrrrt.github.io/applied-coding-bench-results/'
REDIRECT='''<!doctype html>
<meta charset="utf-8">
<title>Applied Coding Bench results have moved</title>
<meta http-equiv="refresh" content="0; url={url}">
<link rel="canonical" href="{url}">
<p>Results and the comparison site have moved to <a href="{url}">{url}</a>.</p>
'''


def result_files(results):
    """Run records in a results folder: runs/<run>/ (this repository's layout) or campaigns/<campaign>/.../ (a results repository's)."""
    return sorted(results.glob('runs/*/fixture-results.json'))+sorted(results.glob('campaigns/*/**/fixture-results.json'))


def load_results(root=ROOT,results=None):
    """Every sample in a results folder (runs/ or campaigns/ layout); by default <root>/results, if any."""
    results=results or root/'results'; base=root if results==root/'results' else results
    models={}; records={}; sources=[]
    for file in result_files(results):
        state=json.loads(file.read_text()); sources.append(file.relative_to(base).as_posix())
        for m in state['models']:
            row={'id':m['id'],'label':label(m),'deployment':m.get('deployment','local')}
            if m.get('constrained_tool_calls'):row['constrained_tool_calls']=True
            if m['id'] in models and row!=models[m['id']]:raise ValueError('Model ID describes different configurations: '+m['id'])
            models[m['id']]=row
        for key,r in state['records'].items():
            # Same preserved evidence referenced by two exports is one attempt.
            identity=sample_identity(r)
            if identity in records and records[identity]['record']!=r:
                raise ValueError('Conflicting sample identity: '+str(identity))
            records[identity]={'record':r,'source':file.relative_to(base).as_posix(),'series':series_of(r)}
    series={}
    for item in records.values():
        r=item['record']
        if item['series'] in series:continue
        base=models[r['model_id']]; epoch=epoch_of(r); profile=profile_of(r)
        suffix=(' · '+epoch if epoch else '')+('' if profile=='standard' else ' · '+profile)
        series[item['series']]=dict(base,id=item['series'],model_id=r['model_id'],label=base['label']+suffix,epoch=epoch,profile=profile)
    order=list(models)
    rows=sorted(series.values(),key=lambda s:(order.index(s['model_id']),s['epoch'] or '',s['profile']!='standard',s['profile']))
    return {'models':rows,'records':list(records.values()),'sources':sources}


def duration(seconds):
    seconds=round(seconds);return f'{seconds//60}:{seconds%60:02d}'


def times(row,data,deployment):
    models={m['id']:m for m in data['models']}; values=[]; together=set()
    for item in data['records']:
        r=item['record']
        if (r['fixture_id'],r['fixture_version'])!=(row['id'],row['version']):continue
        if not r.get('completed') or models[item['series']]['deployment']!=deployment:continue
        sec=r.get('attempt',{}).get('author_seconds',r.get('grade',{}).get('seconds'))
        if sec is not None:values.append(sec);together.add(r.get('policy',{}).get('concurrency',1))
    if not values:return 'Not yet measured'
    span=duration(min(values)) if min(values)==max(values) else duration(min(values))+'–'+duration(max(values))
    return f'{span} (m:ss; {len(values)} completed samples, concurrency {", ".join(map(str,sorted(together)))})'


def fixtures(data):
    descriptions=json.loads((ROOT/'fixtures/documentation.json').read_text())
    rows=[]
    for row in catalog()['fixtures']:
        r=copy.deepcopy(row); fid=r['id']; folder=ROOT/'fixtures'/r['slug']; meta=folder/'fixture.json'
        if r['kind']=='response':
            spec=json.loads(meta.read_text())
            r['prompts']=[(folder/q['prompt']).relative_to(ROOT).as_posix() for q in spec['questions']]
            r['architecture']=spec.get('architecture','Direct response, no guest')
            r['coverage']=spec.get('coverage','')
        else:
            prompt=folder/('issue.md' if fid=='001' else 'starter/ISSUE.md')
            r['prompts']=[prompt.relative_to(ROOT).as_posix()] if prompt.exists() else []
            text=prompt.read_text() if prompt.exists() else ''
            paragraphs=[x.strip() for x in text.split('\n\n') if x.strip() and not x.startswith('#')]
            r['description']='\n\n'.join(paragraphs[:2]) or r.get('description','')
            r['architecture']='; '.join({'linux':'Linux ARM64','darwin':'macOS ARM64','windows':'Windows (native runtime required)'}[x] for x in r['targets'])
            r['coverage']=json.loads(meta.read_text()).get('coverage','') if meta.exists() else ''
        if fid in descriptions:r['description']=descriptions[fid]
        r['why']=WHY[fid]
        r['parameters']=policy(row)
        r['authoring']=r.get('targets',[None])[0] if r['kind']=='coding' else 'Direct response'
        r['grading']=('Deterministic answer checks; an explicit "unsure" is recorded as abstained, not wrong.' if r['kind']=='response' else 'The frozen patch must pass independent checks in every declared grading guest. The starter and reference are qualified separately.')
        r['local_time']=times(r,data,'local');r['cloud_time']=times(r,data,'cloud')
        rows.append(r)
    return rows


def outcome(r):
    s=OUTCOMES.get(r['outcome'],r['outcome'])
    caps=r.get('limits',{})
    hits=caps.get('thinking_limit_hits')
    if hits:s+=f"; thinking cap ×{hits}"+(' (inferred)' if caps.get('budget_hit')=='inferred' else '')
    elif r.get('policy',{}).get('thinking_tokens') is not None and 'thinking_limit_hits' in caps and hits is None:s+='; thinking cap unknown'
    if caps.get('total_limit_hits'):s+=f"; output cap ×{caps['total_limit_hits']}"
    return s


def cell(model,row,data):
    items=[x['record'] for x in data['records'] if x['series']==model['id'] and x['record']['fixture_id']==row['id'] and x['record']['fixture_version']==row['version']]
    if not items:return 'Unavailable' if row['status']=='blocked' else 'Not run'
    items.sort(key=lambda r:r.get('pass',1))
    if len(items)==1:return outcome(items[0])
    passed=sum(r['outcome']=='pass' for r in items)
    return f'{passed}/{len(items)} passes pass; '+', '.join(OUTCOMES.get(r['outcome'],r['outcome']) for r in items)


def build(root=ROOT,results=None,out=None,source_base=None):
    """Without `results`: write this repository's fixture catalog and a site that redirects to the results site.

    With `results`, a results folder: write its tables (RESULTS.md) and the comparison site (`out`,
    default <results>/site); this repository is left alone."""
    external=results is not None
    data=load_results(root,results); rows=fixtures(data)
    defaults=catalog()['defaults']
    lines=['# Fixture catalog','',f'[Model results]({RESULTS_SITE}) · [Methodology](docs/methodology.md)']
    lines += ['', '## Groups', '']+[f'- [{title}](#'+re.sub(r'[^a-z0-9 -]','',title.lower()).replace(' ','-')+')' for title in TITLES.values()]+['- [Defaults](#defaults)']
    lines += ['', 'Output budgets apply per request and include thinking. Mandatory offline settings override the CLI. Observed completion times for each fixture are on the [results site]('+RESULTS_SITE+').','']
    for group,title in TITLES.items():
        subset=[r for r in rows if r['group']==group]
        lines += [f'## {title}','']
        for r in subset:
            fid=r['id']; lines += [f'### F{fid} — {r["name"]}','', f'**Group:** `{group}` · **Version:** {r["version"]} · **Availability:** '+('Native Windows required' if r['status']=='blocked' else 'Available'),'', '**Architecture / OS:** '+r['architecture'],'', '**What it does**','',r['description'],'','**Why it matters**','',r['why'],'']
            if r['prompts']:lines += ['**Prompt:** '+' · '.join(f'[{Path(x).stem}]({x})' for x in r['prompts']),'']
            else:lines += ['**Prompt:** Not available; native execution support is required.','']
            lines += ['**Grading:** '+r['grading']+' '+r['coverage'],'', '**Parameters**','', '| Parameter | Effective value | Override |','|---|---|---|']
            lines += [f'| `{k}` | `{json.dumps(v)}` | '+('Yes' if k in r['overrides'] else '—')+' |' for k,v in r['parameters'].items() if k not in ('fixture_id','fixture_version','kind','group')]
            if r.get('source'):lines += ['', '**Reference:** '+r['source']]
            lines += ['',f'[Results]({RESULTS_SITE})', '']
    lines += ['## Defaults','','**Parameters**','','| Parameter | Value |','|---|---|']+[f'| `{k}` | `{json.dumps(v)}` |' for k,v in defaults.items()]
    if not external:
        (root/'FIXTURES.md').write_text('\n'.join(line.rstrip() for line in lines).rstrip()+'\n')
        # The old comparison-site address forwards to the results site.
        site=root/'site';shutil.rmtree(site,ignore_errors=True);site.mkdir();(site/'index.html').write_text(REDIRECT.format(url=RESULTS_SITE));(site/'.nojekyll').touch()
        return
    docs=HARNESS
    score=['# Model results','',f'[Fixture catalog]({docs}FIXTURES.md) · [Methodology]({docs}docs/methodology.md)','','Each cell shows the graded outcome. With several passes it shows how many passed, then each pass in order.','','Each row is one model under one [oMLX runtime epoch]('+docs+'docs/omlx-runtime.md) (R1, R2, …) and, when it is not the standard profile, one named profile. Rows from different epochs are not directly comparable until a bridge run says so; see [Runtime epochs]('+docs+'docs/campaigns.md#runtime-epochs).','']
    for group,title in TITLES.items():
        subset=[r for r in rows if r['group']==group]
        score += ['## '+title,'', '<details><summary>Show fixtures and model results</summary>','']
        for offset in range(0,len(subset),4):
            block=subset[offset:offset+4]
            score += ['| Model configuration | '+' | '.join('F'+r['id']+' — '+r['name'] for r in block)+' |','|---|'+'---|'*len(block)]
            score += ['| '+m['label']+' | '+' | '.join(cell(m,r,data) for r in block)+' |' for m in data['models']]
            score.append('')
        score+=['</details>','']
    score+=['## Run records','']+[f'- [Measurements]({s.removeprefix("results/")})' for s in data['sources']]
    (results/'RESULTS.md').write_text('\n'.join(score)+'\n')
    # One canonical site data source, without raw reasoning or connection data.
    safe_records=[]
    for item in data['records']:
        r=item['record']; safe=public_export({'schema':1,'models':[],'records':{'r':r}})['records']['r'];safe['source']=item['source'];safe['series']=item['series'];safe['epoch']=epoch_of(r);safe_records.append(safe)
    payload={'schema':1,'models':data['models'],'fixtures':rows,'groups':TITLES,'group_order':list(TITLES),'records':safe_records,
             'source_base':source_base or HARNESS,'epochs':runtime_epochs()}
    site=Path(out) if out else results/'site';site.mkdir(parents=True,exist_ok=True);dump(site/'data.json',payload)
    for name in ('index.html','app.js','leaderboard.js','style.css'):shutil.copy2(root/'web'/name,site/name)
    (site/'.nojekyll').touch()


def runtime_epochs():
    """Pin summary per runtime epoch for the site, with links into the harness repository."""
    spec=json.loads((ROOT/'environment/runtime-epochs.json').read_text()); repo=HARNESS.split('/blob/')[0]
    out={}
    for name,e in spec['epochs'].items():
        at=repo+'/blob/'+(e['pins_commit'] if 'pins_commit' in e else 'main')+'/'
        out[name]=dict({k:v for k,v in e.items() if k!='pins_commit'},current=name==spec['current'],
                       pins_url=at+'environment/environment.json',patches_url=HARNESS+e['patches'],
                       base_url='https://github.com/jundot/omlx/commit/'+e['base'],docs_url=HARNESS+'docs/omlx-runtime.md')
    return out


def current_epoch_mismatches():
    """Fields of the current epoch's summary that disagree with environment/environment.json."""
    spec=json.loads((ROOT/'environment/runtime-epochs.json').read_text()); e=spec['epochs'][spec['current']]
    env=json.loads((ROOT/'environment/environment.json').read_text()); rt=env['reference_runtime']; src=env['omlx_source']
    pinned={'omlx':rt['omlx']['version'],'build':rt['omlx']['build'],'base':src['base'],'backend_tree':src['backend_tree'],
            'bundled_python':rt['omlx']['bundled_python'].removeprefix('Python '),'memory_guard':env['server_profile']['memory.memory_guard_tier'],
            'claude_code':env['claude_code_version'],'host':f"macOS {rt['host']['macos']} ({rt['host']['build']})"}
    out=[k for k,v in pinned.items() if e.get(k)!=v]
    if rt['omlx'].get('epoch')!=spec['current']:out.append('current')
    return out


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--import-results',type=Path);p.add_argument('--run-id')
    p.add_argument('--results',type=Path,help='Results folder (runs/ or campaigns/ layout) to build tables and the comparison site from')
    p.add_argument('--out',type=Path,help='Site folder for --results (default <results>/site)')
    p.add_argument('--source-base',help='URL prefix for run-record links (default: this repository on GitHub)')
    p.add_argument('--into',help='With --results and --import-results: run folder inside the results folder, e.g. campaigns/<id>/R2/runs/<run>')
    a=p.parse_args()
    if a.import_results:
        export=public_export(json.loads(a.import_results.read_text()))
        if a.results:
            parts=(a.into or '').split('/')
            if not a.into or not all(re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._-]*',x) for x in parts):p.error('With --results, give --into as a relative path of simple names')
            dump(a.results.joinpath(*parts)/'fixture-results.json',export)
        else:
            p.error('Results are published in a results repository; give --results and --into')
    if (a.out or a.source_base) and not a.results:p.error('--out and --source-base apply only with --results')
    build(results=a.results.resolve() if a.results else None,out=a.out,source_base=a.source_base)
if __name__=='__main__':main()

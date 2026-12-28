"""Plan, validate and run fixtures for configured models; record every sample without overwriting."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import platform
import signal
import subprocess
import sys
import threading
import time
from types import SimpleNamespace
from urllib.request import Request, urlopen

import catalog
from authoring import author
import budget_check
import deployment
from fixture import ROOT, TARGETS, prepare, write_json, starter_id
from inference import Endpoint, apply_policy
from preflight import grade
import responses
import fixture_tools
import server_config
import storage
import tart_guest
import thinking
import watchdog

BACKENDS = ('endpoint', 'installed')
INSTALLED_APP = '/Applications/oMLX.app'
# Runtime controls that a server must enforce for the standard profile.
STANDARD_CONTROLS = ('context_tokens', 'max_output_tokens', 'thinking_tokens', 'thinking_mode', 'effort',
                     'temperature', 'top_p', 'top_k')
# Fixtures may run at the same time only when all of these agree: they are server or model settings,
# or request controls that would otherwise share one loaded model under different definitions.
BATCH_KEYS = ('context_tokens', 'max_output_tokens', 'thinking_tokens', 'thinking_mode', 'effort',
              'temperature', 'top_p', 'top_k', 'mtp', 'kv_compression', 'ple_placement')
# The only controls a named profile may change on the installed oMLX backend: requests carry them and the
# server settings are checked against them. Other controls change what the server loads.
SAMPLING_CONTROLS = ('temperature', 'top_p', 'top_k')
# The bench, not the server, enforces deadlines, so a named profile may also lengthen them: offloaded
# experts stream from SSD and run several times slower, which would otherwise turn work into timeouts.
DEADLINE_CONTROLS = ('author_seconds', 'transport_timeout_seconds')
OMLX_PROFILE_CONTROLS = SAMPLING_CONTROLS + DEADLINE_CONTROLS
# oMLX memory guard tiers a named profile may select (installed backend). The guard only admits or
# refuses work; it does not change what the model generates.
MEMORY_GUARD_TIERS = ('safe', 'balanced', 'aggressive', 'custom')
SKIPPED = {'outcome': 'skipped', 'completed': False, 'passed': False}


def sha(path):
    # Chunked: guest disks are far larger than memory.
    return deployment.sha256(Path(path))


def resolve(base, value):
    return str((base / Path(value).expanduser()).resolve())


def check_sampling(sampling):
    """A model's own sampling: the values its publisher recommends, and where they are published."""
    if not isinstance(sampling, dict) or not set(sampling) & set(SAMPLING_CONTROLS) or set(sampling) - {*SAMPLING_CONTROLS, 'source'}:
        raise ValueError('Model sampling sets any of temperature, top_p and top_k, with a source')
    if not isinstance(sampling.get('source'), str) or not sampling['source'].strip():
        raise ValueError('Model sampling needs a source: where the publisher recommends these values')
    number = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
    if 'temperature' in sampling and not (number(sampling['temperature']) and sampling['temperature'] >= 0):
        raise ValueError('Model sampling temperature must be 0 or more')
    if 'top_p' in sampling and not (number(sampling['top_p']) and 0 < sampling['top_p'] <= 1):
        raise ValueError('Model sampling top_p must be above 0 and at most 1')
    if 'top_k' in sampling and not (isinstance(sampling['top_k'], int) and not isinstance(sampling['top_k'], bool) and sampling['top_k'] >= 0):
        raise ValueError('Model sampling top_k must be a whole number, 0 (off) or more')


def model_policy(model, policy, profile):
    """A fixture's policy as one model runs it: the model's declared sampling replaces the catalog
    default, unless the named profile sets that control itself. The record keeps where it came from."""
    sampling = model.get('sampling')
    if not sampling:
        return policy
    applied = {k: sampling[k] for k in SAMPLING_CONTROLS if k in sampling and k not in profile.get('overrides', {})}
    return {**policy, **applied, 'sampling_source': sampling['source']} if applied else policy


def load_config(path):
    cfg = json.loads(path.read_text()); base = path.resolve().parent
    if cfg.get('schema') != 1:
        raise ValueError('Expected configuration schema 1')
    if not cfg.get('models'):
        raise ValueError('Configure at least one model')
    profile = cfg.setdefault('profile', {'name': 'standard'})
    if not profile.get('name'):
        raise ValueError('Profile needs a name')
    overrides = profile.get('overrides', {})
    allowed = set(catalog.catalog()['defaults']) - {'passes', 'concurrency', 'guest_cpus', 'guest_mib', 'sudo'}
    if set(overrides) - allowed:
        raise ValueError('Unknown or unsupported profile overrides')
    if profile.get('watchdog', 'enforce') not in ('observe', 'enforce'):
        raise ValueError('Profile watchdog must be observe or enforce')
    if not isinstance(profile.get('stall_seconds', 1800), int) or profile.get('stall_seconds', 1800) < 60:
        raise ValueError('Profile stall_seconds must be an integer of at least 60')
    guard = profile.get('memory_guard')
    if guard is not None:
        if not isinstance(guard, dict) or guard.get('tier') not in MEMORY_GUARD_TIERS or set(guard) - {'tier', 'ceiling_gb'}:
            raise ValueError('Profile memory_guard needs a tier: ' + ', '.join(MEMORY_GUARD_TIERS))
        custom = guard['tier'] == 'custom'
        ceiling = guard.get('ceiling_gb')
        if custom != (ceiling is not None) or (custom and (isinstance(ceiling, bool) or not isinstance(ceiling, (int, float)) or ceiling <= 0)):
            raise ValueError('Profile memory_guard sets ceiling_gb (GB, above 0) exactly when the tier is custom')
        if any(m.get('backend') != 'installed' for m in cfg['models']):
            raise ValueError('Profile memory_guard applies only to the installed oMLX backend')
    if profile['name'] == 'standard' and (overrides or profile.get('unverified_controls') or 'watchdog' in profile or 'stall_seconds' in profile or guard is not None):  # the standard profile enforces the watchdog
        raise ValueError('Changed controls require an explicitly named profile')
    ids = set()
    for m in cfg['models']:
        if not m.get('id') or m['id'] in ids or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for c in m['id']):
            raise ValueError('Model IDs must be unique simple names')
        ids.add(m['id'])
        if m.get('backend') not in BACKENDS:
            raise ValueError('Backend must be one of: ' + ', '.join(BACKENDS))
        if m.get('deployment') not in ('local', 'cloud'):
            raise ValueError('Specify local or cloud deployment')
        if 'key' in m or 'api_key' in m:
            raise ValueError('Use api_key_env, never inline credentials')
        if not 0 < m.get('resident_fraction', 1) <= 1:
            raise ValueError('Resident fraction must be in (0,1]')
        if type(m.get('constrained_tool_calls', False)) is not bool:
            raise ValueError('constrained_tool_calls must be true or false')
        if m.get('constrained_tool_calls') and m['backend'] == 'endpoint':
            raise ValueError('constrained_tool_calls applies only to the installed oMLX backend')
        if type(m.get('trust_remote_code', False)) is not bool:
            raise ValueError('trust_remote_code must be true or false')
        if m.get('trust_remote_code') and m['backend'] == 'endpoint':
            raise ValueError('trust_remote_code applies only to the installed oMLX backend')
        if 'draft_model' in m and (type(m['draft_model']) is not str or not m['draft_model']):
            raise ValueError('draft_model must be the path of a draft model')
        if m.get('draft_model') and m['backend'] != 'installed':
            raise ValueError('draft_model applies only to the installed oMLX backend')
        if m['backend'] == 'endpoint':
            Endpoint(m['url'], m['model'], '', allow_remote=True, auth=m.get('auth', 'bearer'))
        else:
            Endpoint(m['url'], m['model'], '', auth=m.get('auth', 'bearer'))
            m['app'] = resolve(base, m.get('app', INSTALLED_APP))
            m['base_path'] = resolve(base, m.get('base_path', '~/.omlx'))
            if set(overrides) - set(OMLX_PROFILE_CONTROLS):
                raise ValueError('Installed oMLX profiles may change only sampling (temperature, top_p, top_k) and deadlines (author_seconds, transport_timeout_seconds); use an endpoint for other controls')
        if 'sampling' in m:
            check_sampling(m['sampling'])
        if m.get('qualification'):
            m['qualification'] = resolve(base, m['qualification'])
    env = cfg.setdefault('environment', {})
    for key in ('qualification', 'omlx_source', 'lock'):
        if env.get(key):
            env[key] = resolve(base, env[key])
    return cfg


def guest_base(cfg, row, target):
    """The guest a fixture runs in: its own requirement (extra compilers), else the configured base."""
    return row.get('overrides', {}).get(target + '_base') or cfg.get('environment', {}).get(target + '_base')


def effective(row, cfg, internet, passes, concurrency=4):
    if passes < 1 or concurrency < 1:
        raise ValueError('Passes and the concurrent request limit must be positive')
    p = dict(catalog.catalog()['defaults']); p.update(cfg['profile'].get('overrides', {})); p.update(row.get('overrides', {}))
    p.update(fixture_id=row['id'], fixture_version=row['version'], kind=row['kind'], group=row['group'], passes=passes, concurrency=concurrency)
    if row['kind'] == 'coding':
        for target in row.get('targets', []):
            if guest_base(cfg, row, target):
                p[target + '_base'] = guest_base(cfg, row, target)
    p['internet'] = 'off' if internet == 'off' or p['internet'] == 'off' else 'on'
    # The watchdog acts unless a named profile sets it to observe; its rule version is part of the policy.
    if row['kind'] == 'coding':
        p.update(watchdog=cfg['profile'].get('watchdog', 'enforce'), watchdog_version=watchdog.VERSION,
                 stall_seconds=cfg['profile'].get('stall_seconds', 1800))
    if cfg['profile'].get('memory_guard'):
        p['memory_guard'] = dict(cfg['profile']['memory_guard'])
    if p.get('thinking_tokens') is not None and not 0 <= p['thinking_tokens'] < p['max_output_tokens']:
        raise ValueError('Thinking budget must leave answer tokens')
    if p['max_output_tokens'] < 1 or p['context_tokens'] < p['max_output_tokens']:
        raise ValueError('Invalid token limits')
    if row['kind'] == 'coding' and (not p.get('author_seconds') or p['author_seconds'] < 1):
        raise ValueError('Coding deadline must be positive')
    return p


def qualification(cfg, row):
    env = cfg['environment']; path = Path(env['qualification']) / row['slug'] / 'summary.json'
    records = json.loads(path.read_text())
    from fixture_qualification import input_pins
    lock = json.loads(Path(env['lock']).read_text())
    sealed = lock['qualifications'][row['slug']]
    if sealed['summary_sha256'] != sha(path) or sealed['inputs'] != input_pins(row['slug']):
        raise ValueError('Qualification inputs or grader changed')
    for target in TARGETS[row['slug']]:
        for case in ('starter', 'reference'):
            matches = [r for r in records if r['platform'] == target and r['case'] == case and r.get('qualified') and r['base'] == guest_base(cfg, row, target)]
            if len(matches) != 1:
                raise ValueError('Missing qualification: ' + row['slug'] + '/' + target + '/' + case)
    return path


def batch_key(policy):
    return tuple(policy.get(k) for k in BATCH_KEYS)


def model_endpoint(model):
    return Endpoint(model['url'], model['model'], os.environ.get(model.get('api_key_env', ''), ''), auth=model.get('auth', 'bearer'))


def check_installed(model, policies, concurrency, configure, memory_guard=None):
    """Compare the running server with every configuration this selection needs, changing nothing."""
    configuration = server_config.Configuration(model_endpoint(model), model.get('resident_fraction', 1), concurrency,
                                                constrained_tool_calls=model.get('constrained_tool_calls', False),
                                                trust_remote_code=model.get('trust_remote_code', False),
                                                draft_model=model.get('draft_model'),
                                                memory_guard=memory_guard)
    batches = {batch_key(p): p for p in policies}
    found = [(p, configuration.check(p)) for p in (batches.values() or [catalog.catalog()['defaults']])]
    differing = [(p, d) for p, d in found if d['server'] or d['model']]
    if not differing:
        return
    text = '\n'.join((f"For fixture F{p['fixture_id']}:\n" if 'fixture_id' in p else '') + configuration.describe(d) for p, d in differing)
    if configure:
        print(f"{model['id']}: --configure {configure} will change these settings:\n{text}", flush=True)
        return
    note = (f'\nThe selection needs {len(batches)} different configurations, so no single saved state can satisfy it.'
            if len(batches) > 1 else '')
    raise server_config.Mismatch('oMLX configuration differs from the run definition:\n' + text + note +
                                 '\nChange the settings, or pass --configure revert or --configure keep.')


def validate(cfg, rows, planned=None, concurrency=4, configure=None):
    errors = []; env = cfg['environment']
    for m in cfg['models']:
        if m['backend'] == 'installed':
            if not Path(m['app']).is_dir():
                errors.append(m['id'] + ': missing oMLX app')
            if m.get('api_key_env') and not os.environ.get(m['api_key_env']):
                errors.append(m['id'] + ': credential environment variable is unset')
            try:
                check_installed(m, [model_policy(m, r['policy'], cfg['profile']) for r in planned or [] if r['status'] != 'blocked'], concurrency, configure,
                                cfg['profile'].get('memory_guard'))
            except (OSError, KeyError, ValueError) as exc:
                errors.append(m['id'] + ': ' + str(exc))
        else:
            if m.get('api_key_env') and not os.environ.get(m['api_key_env']):
                errors.append(m['id'] + ': credential environment variable is unset')
            if cfg['profile']['name'] == 'standard':
                try:
                    receipt = json.loads(Path(m['qualification']).read_text())
                    if receipt.get('model') != m['model'] or receipt.get('endpoint') != m['url'] or not receipt.get('evidence'):
                        raise ValueError('Qualification does not identify endpoint, model and evidence')
                    required = {k: v for k, v in catalog.catalog()['defaults'].items() if k in STANDARD_CONTROLS}
                    if receipt.get('enforced') != required:
                        raise ValueError('Qualification controls differ from the standard profile')
                except (OSError, KeyError, ValueError) as exc:
                    errors.append(m['id'] + ': ' + str(exc))
    coding_rows = [r for r in rows if r['kind'] == 'coding' and r['status'] == 'active']
    if coding_rows:
        if platform.system() != 'Darwin' or platform.machine() != 'arm64':
            errors.append('Coding fixtures require an Apple silicon Mac')
        for row in coding_rows:
            try:
                qualification(cfg, row)
            except (KeyError, OSError, ValueError) as exc:
                errors.append('F' + row['id'] + ': ' + str(exc))
        if not env.get('lock'):
            errors.append('Coding fixtures require an environment lock')
        else:
            try:
                lock = json.loads(Path(env['lock']).read_text())
                tart = env.get('tart', 'tart')
                if subprocess.check_output([tart, '--version'], text=True).strip() != lock['tart_version']:
                    raise ValueError('Tart version differs from environment lock')
                required = {guest_base(cfg, row, target) for row in coding_rows for target in TARGETS[row['slug']]}
                if required - set(lock['guests']):
                    raise ValueError('Selected guest is not in environment lock')
                for name, pins in lock['guests'].items():
                    folder = Path(os.environ.get('TART_HOME', str(Path.home() / '.tart'))) / 'vms' / name
                    if {f: sha(folder / f) for f in pins} != pins:
                        raise ValueError('Guest bytes differ from environment lock: ' + name)
            except (OSError, KeyError, ValueError, subprocess.SubprocessError) as exc:
                errors.append(str(exc))
    if errors:
        raise ValueError('\n'.join(errors))


def server_activity(ep):
    status = ep.request('/api/status', timeout=10)
    return {k: status.get(k) for k in ('active_requests', 'waiting_requests', 'models_loaded', 'models_loading')}


@contextlib.contextmanager
def endpoint(model, pol, configuration=None):
    """One model, configured for one batch. `configuration` manages an installed server's settings."""
    if model['backend'] == 'endpoint':
        yield Endpoint(model['url'], model['model'], os.environ.get(model.get('api_key_env', ''), ''), allow_remote=True, auth=model.get('auth', 'bearer'))
    else:
        ep = model_endpoint(model)
        busy = server_activity(ep)
        if busy.get('active_requests') or busy.get('waiting_requests'):
            raise ValueError(f'The installed oMLX server is busy: {busy}. Stop other clients before a run.')
        configuration.apply(pol)
        configuration.admin.load()
        ep.exclusive = ep.full_thinking = True
        yield ep


def server_error(path, status=None):
    """True if the server failed a request instead of the model answering it.

    oMLX can report a failure in a 200 reply: either an error body (a memory-guard abort) or an
    empty completion with no output tokens at all (a Metal out-of-memory during prefill, logged
    only by the server). The model never produces a reply with zero tokens, so both count.
    """
    if status is not None and (status >= 500 or status == 409):
        return True
    if not path or not path.exists():
        return False
    for line in path.read_text(errors='replace').splitlines():
        try:
            data = json.loads(line[6:] if line.startswith('data: ') else line)
        except ValueError:
            continue
        if not isinstance(data, dict):
            continue
        if data.get('type') == 'error' or empty_reply(data):
            return True
    return False


def empty_reply(data):
    """A finished Messages reply that generated nothing: a whole message or a stream's final delta."""
    if data.get('type') == 'message_delta':
        usage = data.get('usage') or {}
        return data.get('delta', {}).get('stop_reason') is not None and usage.get('output_tokens') == 0
    if data.get('type') == 'message' or 'content' in data:
        usage = data.get('usage') or {}
        return not data.get('content') and not usage.get('output_tokens')
    return False


def read_stream(path):
    """Stop reason, usage and thinking text from one saved response (event stream or plain JSON)."""
    stop = None; usage = {}; text = []
    raw = path.read_text(errors='replace')
    try:
        whole = json.loads(raw)
    except ValueError:
        whole = None
    if isinstance(whole, dict):
        return (whole.get('stop_reason'), whole.get('usage') or {},
                ''.join(b.get('thinking', '') for b in whole.get('content', []) if b.get('type') == 'thinking'))
    for line in raw.splitlines():
        if not line.startswith('data: '):
            continue
        try:
            data = json.loads(line[6:])
        except ValueError:
            continue
        if data.get('type') == 'message_delta':
            stop = data.get('delta', {}).get('stop_reason', stop)
            usage.update(data.get('usage', {}))
        elif data.get('type') == 'content_block_delta' and data.get('delta', {}).get('type') == 'thinking_delta':
            text.append(data['delta'].get('thinking', ''))
    return stop, usage, ''.join(text)


def response_limits(folder, ep, budget):
    """Per-request stop reasons, usage and thinking from the gateway log, plus the observer's events."""
    requests = []; texts = []; errors = 0
    log = folder / 'inference.jsonl'
    if log.exists():
        for line in log.read_text().splitlines():
            r = json.loads(line)
            if r['endpoint'] != '/v1/messages':
                continue
            stop, usage, text = None, {}, ''
            errors += server_error(folder / r['response_file'] if r.get('response_file') else None, r.get('status'))
            if r.get('response_file') and (folder / r['response_file']).exists():
                stop, usage, text = read_stream(folder / r['response_file'])
                if r.get('loop_cut'):
                    # Ended by the watchdog, not by the output cap.
                    stop = 'loop_cut'; usage = {**usage, 'output_tokens': r['loop_cut'].get('output_tokens')}
            requests.append({'agent_max_tokens': r.get('agent_max_tokens'), 'effective': r['sampling'],
                             'stop_reason': stop, 'usage': usage, 'server_request_id': r.get('server_request_id'),
                             'request_sha256': r['request_sha256']})
            texts.append(text)
    audit = getattr(ep, 'audit_dir', None)
    ids = {r['server_request_id'] for r in requests if r['server_request_id']}
    observed = [e for e in budget_check.events(audit) if e.get('request') in ids] if audit else []
    for request, text in zip(requests, texts):
        own = [e for e in observed if request['server_request_id'] and e.get('request') == request['server_request_id']]
        request['thinking'] = thinking.measure(ep, budget, text, request['usage'], own)
    return {'requests': requests, 'audit': observed, 'server_errors': errors,
            'total_limit_hits': sum(r['stop_reason'] == 'max_tokens' for r in requests),
            'loop_cuts': sum(r['stop_reason'] == 'loop_cut' for r in requests),
            **thinking.summarize([r['thinking'] for r in requests], budget)}


def usage_summary(limits, transcript):
    """Tokens and agent turns for one attempt."""
    output = sum((r.get('usage') or {}).get('output_tokens') or 0 for r in limits.get('requests', []))
    turns = 0
    if transcript.exists():
        for line in transcript.read_text(errors='replace').splitlines():
            try:
                item = json.loads(line)
            except ValueError:
                continue
            turns += isinstance(item, dict) and item.get('type') == 'assistant'
    return {'model_requests': len(limits.get('requests', [])), 'output_tokens': output, 'assistant_turns': turns}


def coding(cfg, row, pol, ep, dest):
    with fixture_tools.using(row['id']):
        return _coding(cfg, row, pol, ep, dest)


def _coding(cfg, row, pol, ep, dest):
    env = cfg['environment']; prepared = dest / 'fixture'; prepare(row['slug'], prepared, env.get('omlx_source'))
    q = qualification(cfg, row); qr = json.loads(q.read_text())
    if any(r['starter_sha256'] != starter_id(prepared) for r in qr):
        raise ValueError('Qualified starter differs')
    args = SimpleNamespace(tart=env.get('tart', 'tart'), linux_base=guest_base(cfg, row, 'linux'), darwin_base=guest_base(cfg, row, 'darwin'), internet=pol['internet'], context=pol['context_tokens'], fixture_policy=pol)
    folder = dest / 'author'; folder.mkdir()
    record = author(args, ep, folder, row['slug'], prepared, TARGETS[row['slug']][0], pol['author_seconds'])
    if record['outcome'] == 'infrastructure_error':
        raise ValueError('No successful model request; inspect private attempt evidence')
    patch = (folder / 'submission.patch').read_bytes(); grades = {}
    if record['outcome'] == 'submitted':
        for target in TARGETS[row['slug']]:
            grades[target] = grade(args.tart, guest_base(cfg, row, target), target, row['slug'], prepared, patch, dest / ('grade-' + target))
    passed = bool(grades) and all(r['exit_status'] == 0 and r['grade']['passed'] for r in grades.values())
    limits = response_limits(folder, ep, pol.get('thinking_tokens'))
    if limits['server_errors'] and record['outcome'] != 'submitted':
        raise ValueError(f"Sample ended {record['outcome']} after {limits['server_errors']} server errors")
    record['usage_summary'] = usage_summary(limits, folder / 'transcript.jsonl')
    record['transcript_sha256'] = sha(folder / 'transcript.jsonl') if (folder / 'transcript.jsonl').exists() else None
    return {'attempt': record, 'grades': grades, 'passed': passed, 'completed': record['outcome'] == 'submitted',
            'outcome': 'pass' if passed else 'fail' if record['outcome'] == 'submitted' else record['outcome'],
            'limits': limits, 'source_sha256': sha(folder / 'submission.patch')}


def response(row, pol, ep, dest):
    if pol['internet'] != 'off':
        raise ValueError('Response fixtures must be offline')
    spec = responses.load(row['slug']); graded = {}; hashes = {}; measured = []; seconds = 0.0
    for question in spec['questions']:
        body = apply_policy({**responses.body(ep.model, question), 'max_tokens': pol['max_output_tokens']}, pol)
        write_json(dest / f"request-{question['id']}.json", body)
        events = []
        with getattr(ep, 'slots', None) or contextlib.nullcontext():
            start = time.monotonic()
            if getattr(ep, 'audit_dir', None):
                reply = budget_check.request(ep, body, pol['transport_timeout_seconds']); raw = reply['response']; events = reply['audit']
            else:
                req = Request(ep.url + '/v1/messages', data=json.dumps(body).encode(), headers={'Content-Type': 'application/json', 'anthropic-version': '2023-06-01', **ep.headers()})
                with urlopen(req, timeout=pol['transport_timeout_seconds']) as r:
                    raw = json.load(r)
            elapsed = time.monotonic() - start
        seconds += elapsed
        write_json(dest / f"raw-{question['id']}.json", raw)
        hashes[question['id']] = sha(dest / f"raw-{question['id']}.json")
        if raw.get('type') == 'error' or 'content' not in raw or empty_reply(raw):
            raise ValueError('Server error instead of a reply: ' + str((raw.get('error') or {}).get('code') or (raw.get('error') or {}).get('type')))
        reasoning = ''.join(b.get('thinking', '') for b in raw.get('content', []) if b.get('type') == 'thinking')
        measured.append(thinking.measure(ep, pol.get('thinking_tokens'), reasoning, raw.get('usage'), events))
        graded[question['id']] = {**responses.grade_question(question, raw), 'seconds': elapsed, 'thinking': measured[-1]}
    result = responses.outcome(graded)
    return {'outcome': result, 'passed': result == 'pass', 'completed': all(g['answered'] for g in graded.values()),
            'grade': {'questions': graded, 'seconds': seconds},
            'limits': {'total_limit_hits': sum(g['stop_reason'] == 'max_tokens' for g in graded.values()),
                       **thinking.summarize(measured, pol.get('thinking_tokens'))},
            'attempt': {'usage': {'model_requests': len(graded), 'output_tokens': sum(g.get('output_tokens') or 0 for g in graded.values())}},
            'source_sha256': hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest(), 'replies_sha256': hashes}


def same_fixture(a, b):
    """A fixture plan is unchanged if everything but the requested pass count matches."""
    strip = lambda f: {**f, 'policy': {k: v for k, v in f['policy'].items() if k != 'passes'}}
    return strip(a) == strip(b)


def deployment_receipt(model):
    """What a model's samples ran against, as observed; nothing here is compared with an expected value."""
    if model['backend'] == 'installed':
        # Settings are checked against the run definition before every batch.
        cli = Path(model['app']) / 'Contents/MacOS/omlx-cli'
        return {'model': model['model'], **deployment.app_identity(cli),
                'server_profile': deployment.environment()['server_profile'],
                'resident_fraction': model.get('resident_fraction', 1),
                'constrained_tool_calls': model.get('constrained_tool_calls', False),
                'trust_remote_code': model.get('trust_remote_code', False),
                # Only when declared, so receipts of models without a drafter do not change.
                **({'draft_model': Path(model['draft_model']).name} if model.get('draft_model') else {})}
    return {'model': model['model'], 'revision': model.get('revision'),
            'qualification_sha256': sha(model['qualification']) if model.get('qualification') else None}


def clear_prompt_cache(ep):
    """Empty oMLX's SSD and hot prompt caches, which hold every model's entries, not just this one's."""
    admin = server_config.Admin(ep)
    for path in ('/admin/api/ssd-cache/clear', '/admin/api/hot-cache/clear'):
        admin.call(path, 'POST', {}, timeout=600)


def run_batch(cfg, model, jobs, ep, results, save_result, concurrency, max_guests, clear_cache=False):
    """Run jobs that share one configuration, with at most `concurrency` model requests in flight.

    Coding jobs are also limited to `max_guests` virtual machines. Their agents draw requests
    from the same slots as response jobs, so a single guest can use several.
    """
    ep.slots = threading.BoundedSemaphore(concurrency)
    stopping = threading.Event()

    def attempt_one(row, attempt, key):
        dest = results / key; pol = row['policy']
        if stopping.is_set():
            return
        if dest.exists():
            save_result(model, row, attempt, key, dict(SKIPPED))
            print('Unresolved sample preserved:', key, flush=True); return
        dest.mkdir(parents=True); write_json(dest / 'policy.json', pol)
        shared = getattr(ep, 'exclusive', False)
        try:
            before = server_activity(ep) if shared else None
            cache_before = storage.size(Path(model['base_path']) / 'cache') if shared else None
            if clear_cache:
                clear_prompt_cache(ep)
            start = time.monotonic()
            result = coding(cfg, row, pol, ep, dest) if row['kind'] == 'coding' else response(row, pol, ep, dest)
            result['machine_seconds'] = time.monotonic() - start
            if clear_cache:
                result['prompt_cache_cleared'] = True
            if shared:
                result['shared_server'] = {'before': before, 'after': server_activity(ep)}
                # The app owns this cache; the bench only reports its growth.
                result['shared_server']['app_cache_bytes'] = {'before': cache_before, 'after': storage.size(Path(model['base_path']) / 'cache')}
        except Exception as exc:
            if stopping.is_set():
                return
            write_json(dest / 'error.json', {'type': type(exc).__name__, 'message': str(exc)})
            result = dict(SKIPPED)
            print('Infrastructure invocation preserved; continuing:', key, type(exc).__name__, flush=True)
        if not stopping.is_set():
            # Save the evidence before moving on.
            save_result(model, row, attempt, key, result, persist=True)

    # Separate pools, so waiting for a guest never holds up response fixtures. Guests beyond
    # the request limit would only spend their deadline waiting for a slot.
    responders = ThreadPoolExecutor(max_workers=concurrency)
    authors = ThreadPoolExecutor(max_workers=min(max_guests, concurrency))
    try:
        for future in as_completed([(authors if job[0]['kind'] == 'coding' else responders).submit(attempt_one, *job) for job in jobs]):
            future.result()
    except BaseException:
        # Interrupted: record nothing further and end the guests so their attempts return.
        stopping.set()
        tart_guest.stop_all()
        raise
    finally:
        for pool in (authors, responders):
            pool.shutdown(wait=True, cancel_futures=True)


def main(argv=None):
    # A stopped run (SIGTERM) still unwinds, so servers, guests and changed settings are cleaned up.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode', choices=['plan', 'validate', 'run', 'report'])
    p.add_argument('--config', type=Path)
    p.add_argument('--id', nargs='+', help='Fixture IDs, e.g. F002 F003 101')
    p.add_argument('--group', nargs='+', help='Fixture groups listed in FIXTURES.md')
    p.add_argument('--model', nargs='+')
    p.add_argument('--passes', type=int, default=3, help='Passes per fixture (independent samples, default 3); raising it later adds only the missing passes')
    p.add_argument('--max-concurrent-requests', dest='concurrency', metavar='N', type=int, default=4, help='Most model requests in flight, as configured in oMLX (default 4); only fixtures with identical settings run together')
    p.add_argument('--max-guests', type=int, default=1, help='Most virtual machines at once for coding fixtures (default 1; macOS allows two macOS guests); does not limit requests per guest')
    p.add_argument('--configure', choices=['revert', 'keep'], help='Change the installed oMLX settings to match the run, then restore them or leave them. Without this flag a mismatch rejects the run')
    p.add_argument('--skip-published', action='store_true', help='Skip passes that published results already record, so only missing ones are added')
    p.add_argument('--series', help='Optional label stored on each new sample, such as the name of a test round; published results show one row per model and series')
    p.add_argument('--published', type=Path, help='Results folder for --skip-published (runs/ or campaigns/ layout), such as a clone of the results repository')
    p.add_argument('--internet', choices=['on', 'off'], default='on', help='off keeps every fixture offline; on (default) allows internet only where a custom profile turns it on')
    p.add_argument('--results', type=Path, default=ROOT / 'runs/results')
    p.add_argument('--keep-failed-guests', action='store_true', help='Keep a failed disposable guest after saving its diagnostics')
    p.add_argument('--clear-prompt-cache', dest='clear_cache', action='store_true', help='For timing measurements only; by default the cache is left alone and its state is unknown. Empties the oMLX prompt caches (every model\'s) before each attempt, so each starts cold. Needs --max-concurrent-requests 1 and --max-guests 1')
    a = p.parse_args(argv)
    if a.max_guests < 1:
        p.error('--max-guests must be positive')
    if a.clear_cache and (a.concurrency != 1 or a.max_guests != 1):
        p.error('--clear-prompt-cache needs --max-concurrent-requests 1 and --max-guests 1, so samples do not disturb each other\'s cache')
    if not a.config and a.mode != 'plan':
        p.error('--config is required; see examples/endpoint.json, examples/omlx.json and examples/installed.json')
    cfg = load_config(a.config) if a.config else {'schema': 1, 'profile': {'name': 'standard'}, 'environment': {}, 'models': []}
    rows = catalog.select(a.id, a.group)
    if a.model:
        if set(a.model) - {m['id'] for m in cfg['models']}:
            p.error('Unknown model ID')
        cfg['models'] = [m for m in cfg['models'] if m['id'] in a.model]
    if a.clear_cache and any(m['backend'] == 'endpoint' for m in cfg['models']):
        p.error('--clear-prompt-cache needs oMLX\'s admin API, so it works only with the installed and omlx backends')
    if a.keep_failed_guests:
        from guest_diagnostics import KEEP_ENV
        os.environ[KEEP_ENV] = '1'  # Read by the Tart wrapper in its child processes.
    planned = [{**r, 'policy': effective(r, cfg, a.internet, a.passes, a.concurrency)} for r in rows]
    state = {'schema': 1, 'models': cfg['models'], 'fixtures': planned, 'passes': a.passes, 'internet_flag': a.internet, 'records': {}, 'status': 'prepared'}
    if a.mode == 'plan':
        print(json.dumps(state, indent=2)); return
    if a.mode == 'validate':
        validate(cfg, rows, planned, a.concurrency, a.configure)
        print('Configuration and local prerequisites verified; no inference started.'); return
    if a.mode == 'report' and not (a.results / 'matrix.json').exists():
        raise FileNotFoundError('No result matrix to report')
    a.results.mkdir(parents=True, exist_ok=True)
    with (a.results / '.lock').open('w') as lease:
        fcntl.flock(lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
        matrix = a.results / 'matrix.json'
        if matrix.exists():
            saved = json.loads(matrix.read_text())
            if saved['internet_flag'] != a.internet:
                raise ValueError('Changed controls need a fresh results directory')
            if a.mode == 'run' and a.passes < saved['passes']:
                raise ValueError('Passes can be added but not removed; use --passes ' + str(saved['passes']) + ' or more')
            current = {f['id']: f for f in planned}; old = {f['id']: f for f in saved['fixtures']}
            if a.mode == 'run' and any(not same_fixture(old[k], v) for k, v in current.items() if k in old):
                raise ValueError('Changed fixture or concurrent request limit needs a fresh result directory')
            was = {m['id']: m.get('sampling') for m in saved['models']}
            if a.mode == 'run' and any(m['id'] in was and was[m['id']] != m.get('sampling') for m in cfg['models']):
                raise ValueError('Changed model sampling needs a fresh results directory')
            state = saved
            # Only a run adopts new fixture definitions; a report keeps what was recorded.
            state['fixtures'] = list((old | current if a.mode == 'run' else current | old).values())
            state['passes'] = max(saved['passes'], a.passes) if a.mode == 'run' else saved['passes']
            state['models'] = list(({m['id']: m for m in saved['models']} | {m['id']: m for m in cfg['models']}).values())
        if a.mode == 'report':
            from public_site import public_export
            write_json(a.results / 'fixture-results.json', public_export(state)); print(a.results / 'fixture-results.json'); return
        validate(cfg, rows, planned, a.concurrency, a.configure)
        state['controller_sha256'] = catalog.policy_id(deployment.source_pins())
        # A folder may hold samples from several deployments (an updated app, a changed model setting):
        # each record names its receipt by hash, and the receipts are kept here.
        receipts = {m['id']: deployment_receipt(m) for m in cfg['models']}
        seen = state.setdefault('deployments', {})
        for key, old in list(seen.items()):
            if 'model_id' not in old:  # Written before a folder could hold several deployments: keyed by model ID.
                del seen[key]; seen[catalog.policy_id(old)] = {'model_id': key, **old}
        for model_id, receipt in receipts.items():
            seen[catalog.policy_id(receipt)] = {'model_id': model_id, **receipt}
        writing = threading.Lock()

        def save_result(model, row, attempt, key, result, persist=False):
            result.update(profile=cfg['profile'], controller_lock_sha256=state['controller_sha256'],
                          environment_sha256=sha(cfg['environment']['lock']) if cfg['environment'].get('lock') and Path(cfg['environment']['lock']).exists() else None,
                          model_id=model['id'], fixture_id=row['id'], fixture_version=row['version'], pass_number=attempt, policy=row['policy'],
                          **({'series': a.series} if a.series else {}))
            result['pass'] = attempt
            result['deployment_sha256'] = catalog.policy_id(receipts[model['id']])
            with writing:
                if persist:
                    write_json(a.results / key / 'result.json', result)
                state['records'][key] = result; state['status'] = 'running'; write_json(matrix, state)

        published = set()
        if a.skip_published:
            from public_site import load_results, sample_identity
            if not a.published:
                raise ValueError('--skip-published needs --published: the results folder to compare with')
            published = {sample_identity(r['record']) for r in load_results(results=a.published.resolve())['records']}
        configurations = []
        try:
            for model in cfg['models']:
                configuration = None
                if model['backend'] == 'installed':
                    # One benched model in memory at a time; the app reloads others on demand.
                    for previous in configurations:
                        if previous.admin.endpoint.model != model['model']:
                            with contextlib.suppress(OSError, ValueError):
                                previous.admin.unload()
                    configuration = server_config.Configuration(
                        model_endpoint(model), model.get('resident_fraction', 1), a.concurrency, a.configure,
                        record=a.results / f"previous-settings-{model['id']}-{time.time_ns()}.json",
                        constrained_tool_calls=model.get('constrained_tool_calls', False),
                        trust_remote_code=model.get('trust_remote_code', False),
                        draft_model=model.get('draft_model'),
                        memory_guard=cfg['profile'].get('memory_guard'))
                    configurations.append(configuration)
                batches = {}
                for row in ({**r, 'policy': model_policy(model, r['policy'], cfg['profile'])} for r in planned):
                    for attempt in range(1, a.passes + 1):
                        key = f"{model['id']}/F{row['id']}-v{row['version']}/pass-{attempt:03}"
                        if key in state['records'] or (model['id'], row['id'], row['version'], attempt,
                                                       a.series, cfg['profile']['name']) in published:
                            continue
                        if row['status'] == 'blocked':
                            save_result(model, row, attempt, key, dict(SKIPPED)); continue
                        batches.setdefault(batch_key(row['policy']), []).append((row, attempt, key))
                for jobs in batches.values():
                    runtime = a.results / 'runtime' / model['id'] / str(time.time_ns())
                    try:
                        with endpoint(model, jobs[0][0]['policy'], configuration) as ep:
                            run_batch(cfg, model, jobs, ep, a.results, save_result, a.concurrency, a.max_guests, a.clear_cache)
                    except Exception as exc:
                        runtime.parent.mkdir(parents=True, exist_ok=True)
                        write_json(runtime.parent / (runtime.name + '-error.json'), {'type': type(exc).__name__, 'message': str(exc)})
                        for row, attempt, key in jobs:
                            if key not in state['records']:
                                save_result(model, row, attempt, key, dict(SKIPPED))
                        print('Model setup failed; continuing:', model['id'], type(exc).__name__, flush=True)
        finally:
            # Newest first, so settings shared by several models end at their original values.
            for configuration in reversed(configurations):
                try:
                    configuration.restore()
                except Exception as exc:
                    print(f'Could not restore oMLX settings ({type(exc).__name__}: {exc}); previous values are in {configuration.record}', flush=True)
        state['status'] = 'complete_with_skips' if any(r['outcome'] == 'skipped' for r in state['records'].values()) else 'complete'
        write_json(matrix, state)
        from public_site import public_export
        write_json(a.results / 'fixture-results.json', public_export(state))


if __name__ == '__main__':
    main()

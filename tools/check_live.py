"""Advisory check of every approved live project URL.

    python tools/check_live.py            # print a report
    python tools/check_live.py --json     # machine-readable report

Policy (SWIPAS_AGILE_PLAN.md, D-010): a project is highlighted only when the owner
has approved it (`status: "live"` + `live.approved: true`). This script never edits
the data. It reports reachability and whether the site allows iframe embedding, so
the owner can (a) un-approve a broken site before release and (b) choose
`preview_mode` ("iframe" when embeddable, otherwise "screenshots").
"""
import json
import os
import sys
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def check(url, timeout=12):
    req = urllib.request.Request(url, headers={'User-Agent': 'swipas-live-check/1.0'})
    result = {'url': url, 'ok': False, 'status': None, 'embeddable': None, 'reason': ''}
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            result['status'] = resp.status
            result['ok'] = 200 <= resp.status < 400
            xfo = (resp.headers.get('X-Frame-Options') or '').lower()
            csp = (resp.headers.get('Content-Security-Policy') or '').lower()
            blocked = xfo in ('deny', 'sameorigin')
            if 'frame-ancestors' in csp:
                fa = csp.split('frame-ancestors', 1)[1].split(';', 1)[0]
                if "'none'" in fa or ("'self'" in fa and '*' not in fa):
                    blocked = True
            result['embeddable'] = not blocked
            if blocked:
                result['reason'] = 'X-Frame-Options/CSP blocks embedding'
    except urllib.error.HTTPError as e:
        result['status'] = e.code
        result['reason'] = f'HTTP {e.code}'
    except Exception as e:  # network errors, timeouts, TLS problems
        result['reason'] = type(e).__name__ + ': ' + str(e)[:120]
    return result


def main():
    with open(os.path.join(ROOT, 'data', 'projects.json'), encoding='utf-8') as f:
        projects = json.load(f)
    report = []
    for p in projects:
        live = p.get('live') or {}
        if p.get('status') != 'live' or not live.get('url'):
            continue
        r = check(live['url'])
        r['id'] = p['id']
        r['preview_mode'] = p.get('preview_mode')
        report.append(r)
    if '--json' in sys.argv:
        print(json.dumps(report, indent=2))
        return
    for r in report:
        state = 'OK  ' if r['ok'] else 'FAIL'
        emb = {True: 'embeddable', False: 'NOT embeddable', None: 'unknown'}[r['embeddable']]
        hint = ''
        if r['embeddable'] is False and r['preview_mode'] == 'iframe':
            hint = '  -> consider preview_mode "screenshots"'
        print(f"{state} {r['id']:<22} {r['status']}  {emb}  {r['reason']}{hint}")


if __name__ == '__main__':
    main()

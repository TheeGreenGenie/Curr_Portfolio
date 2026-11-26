"""Checkpoint 8: automated WCAG 2.2 A/AA audit with axe-core 4.10.2 (vendored, MPL-2.0).

Fails on any violation (all impacts) for the WCAG A/AA rule tags. Manual screen-reader
testing is still required and is tracked in SWIPAS_AGILE_PLAN.md.
"""
import os

import pytest

AXE = os.path.join(os.path.dirname(__file__), 'vendor', 'axe.min.js')
PAGES = ['/', '/#explore', '/creator', '/creator#contact', '/poetry', '/poetry/shitty-poetry-1',
         '/poetry/shitty-poetry-1/myself', '/projects', '/projects/more', '/projects/vocalytics',
         '/projects/ticket-leader', '/documents/resume', '/nope', '/poetry/selfishness-book-1/l']

RUN = """async () => {
  const r = await axe.run(document, {
    runOnly: {type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']},
    resultTypes: ['violations'],
  });
  return r.violations.map(v => ({id: v.id, impact: v.impact, help: v.help,
    nodes: v.nodes.slice(0, 3).map(n => n.target.join(' ') + ' :: ' + n.failureSummary.split('\\n').slice(0, 2).join(' '))}));
}"""


@pytest.mark.parametrize('w,h', [(390, 844), (1440, 900)])
def test_no_axe_violations(new_page, base_url, w, h):
    page = new_page(None, w, h, reduced=True)     # static poster: deterministic audit
    found = []
    for path in PAGES:
        page.goto(base_url + path, wait_until='load')
        page.wait_for_timeout(300)
        page.add_script_tag(path=AXE)
        for v in page.evaluate(RUN):
            found.append(f"{path} @{w}: [{v['impact']}] {v['id']} — {v['help']} :: {v['nodes']}")
    assert not found, '\n'.join(found)


def test_menu_dialog_has_no_violations(new_page, base_url):
    page = new_page('/', reduced=True)
    page.click('#sw-menu-open')
    page.add_script_tag(path=AXE)
    assert page.evaluate(RUN) == []

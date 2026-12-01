"""Render findings against immutable, embedded line snapshots."""
from html import escape


STYLE = """
*{box-sizing:border-box}
body{margin:0;background:#f4f7f4;color:#162934;font:16px/1.55 system-ui,sans-serif}
header,main{padding:18px max(5vw,calc((100vw - 68rem)/2))}
header{background:#102a31;color:white;font-weight:700}
h1{margin:.4em 0;letter-spacing:-.04em;font-size:clamp(2rem,4vw,3rem)}
h2{margin:.1em 0 .5em;font-size:1.25rem}
article,section{margin:1rem 0;background:white;border:1px solid #cbd8d6;border-radius:10px;padding:1.2rem}
article{border-left:4px solid #007a66}
a{color:#07594e}p{margin:.5em 0}code,small{overflow-wrap:anywhere}
.refs{display:flex;flex-wrap:wrap;gap:6px}.refs a{padding:2px 7px;background:#e3f3eb;border-radius:4px}
.line{display:flex;gap:1em;font:14px/1.55 Consolas,monospace;scroll-margin:2rem;padding:1px 4px}
.line a{min-width:3em;text-align:right;user-select:none}.line code{white-space:pre-wrap}
.line:target{background:#fff1c5;outline:2px solid #956519}.note{color:#52656c}
"""


def render(snapshots, sections, warning=None):
    index = {ref: f"{s.key} · {s.name}:{i}" for s in snapshots
             for i, (ref, _) in enumerate(s.numbered(), 1)}
    parts = ['<!doctype html><html lang="en"><head><meta charset="utf-8">',
             '<meta name="viewport" content="width=device-width,initial-scale=1">',
             '<title>Firmware diagnostic report | LabTrace AI</title>',
             f'<style>{STYLE}</style></head><body><header>LabTrace AI</header><main><h1>Firmware diagnostic report</h1>']
    if warning:
        parts.append(f'<p class="note">Model analysis unavailable. {escape(warning)}</p>')
    for label, finding in sections:
        parts.extend([f'<article><small>{escape(label)}</small><h2>{escape(finding.title)}</h2>',
                      f'<p>{escape(finding.detail)}</p><p><strong>Next check</strong> · {escape(finding.next_check)}</p>'])
        links = [f'<a href="#{ref}">{escape(index[ref])}</a>' for ref in dict.fromkeys(finding.refs)]
        if links:
            parts.append('<nav aria-label="Evidence citations" class="refs">' + ''.join(links) + '</nav>')
        parts.append('</article>')
    parts.append('<h2>Input snapshots</h2>')
    for s in snapshots:
        parts.append(f'<section><h2>{s.key} · {escape(s.name)}</h2><p><small>SHA-256 <code>{s.sha256}</code></small></p>')
        for i, (ref, line) in enumerate(s.numbered(), 1):
            parts.append(f'<div class="line" id="{ref}"><a href="#{ref}" aria-label="Line {i}">{i}</a><code>{escape(line)}</code></div>')
        parts.append('</section>')
    parts.append('</main></body></html>')
    return '\n'.join(parts)

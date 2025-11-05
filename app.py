from flask import Flask, request, render_template_string
from markupsafe import Markup, escape
from punct_variants import evaluate_punctuation_interchangeability

app = Flask(__name__)

TEMPLATE = """
<!doctype html>
<html>
<head>
<meta charset="utf-8">
<title>Punctuation Variants – Local</title>
<style>
body { font-family: system-ui, -apple-system, Segoe UI, Roboto, Helvetica, Arial, sans-serif; margin: 2rem; }
form { max-width: 880px; }
label { display:block; font-weight:600; margin: 0.5rem 0 0.25rem; }
input[type=text] { width: 420px; padding: 8px; font-size: 16px; }
textarea { width: 100%; height: 280px; padding: 10px; font-size: 16px; line-height: 1.4; }
button { margin-top: 1rem; padding: 10px 16px; font-size: 16px; cursor: pointer; }
.result { max-width: 880px; margin-top: 2rem; }
.result h2 { margin: 0 0 0.5rem; }
.block { white-space: pre-wrap; border: 1px solid #ddd; padding: 14px; border-radius: 8px; background: #fafafa; }
.count { font-weight: 700; color: #0b7; }
mark { background: #fff3b0; padding: 0 2px; border-radius: 2px; }
footer { margin-top: 2rem; color: #666; font-size: 14px; }
kbd { background:#eee; border:1px solid #ccc; border-bottom-width:2px; padding:2px 5px; border-radius:4px; }
.small { color:#666; font-size: 14px; }
ul { margin-top: 0.25rem; }
</style>
<script>
document.addEventListener('DOMContentLoaded', function() {
  const form = document.querySelector('form');
  const txt = document.querySelector('textarea');
  txt.addEventListener('keydown', function(e) {
    if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') { form.submit(); }
  });
});
</script>
</head>
<body>
<h1>Punctuation Variants – Local</h1>
<form method="POST">
  <label for="recipient">Unique recipient name</label>
  <input id="recipient" name="recipient" type="text" required value="{{ recipient|default('') }}">
  <label for="text">Text</label>
  <textarea id="text" name="text" required>{{ text|default('') }}</textarea>
  <div><button type="submit">Create custom block</button> <span style="color:#888;">(press <kbd>Ctrl</kbd>/<kbd>⌘</kbd> + <kbd>Enter</kbd>)</span></div>
</form>

{% if custom_block is defined %}
<div class="result">
  <h2>Custom block (original punctuation)</h2>
  <div class="block">{{ custom_block }}</div>

  <h2>Customized punctuation variant</h2>
  <div class="block">{{ highlighted_variant|safe }}</div>
  <div class="small">We applied one safe alternative at each non-overlapping toggle (first distinct alternative).</div>

  <h2>Total allowed customizations</h2>
  <div class="count">{{ total_versions }}</div>

  <details style="margin-top:1rem;">
    <summary>Show detected toggles</summary>
    <ul>
    {% for t in toggles %}
      <li><code>{{ t.rule }}</code> — original: <code>{{ t.original }}</code> → alternatives: <code>{{ ", ".join(t.alternatives) }}</code></li>
    {% endfor %}
    </ul>
  </details>
</div>
{% endif %}

<footer>Runs your local <code>punct_variants.py</code> to compute and apply safe punctuation toggles.</footer>
</body>
</html>
"""

def create_custom_block(text, name):
    name = (name or "").strip()
    if not name:
        return text
    return f"{text.rstrip()}\n\n—Copy for {name}—"

def apply_non_overlapping_first_alternative(text: str, toggles: list) -> tuple[str, str]:
    """
    Apply a deterministic, meaning-preserving set of swaps:
    - Sort toggles by start index
    - Apply only non-overlapping ones
    - For each, choose the first alternative that actually changes the text
    Returns (plain_variant, highlighted_html_variant)
    """
    # Sort by start, end
    ts = sorted(toggles, key=lambda t: (t["span"][0], t["span"][1]))
    result_parts = []
    result_parts_marked = []

    i = 0
    cursor = 0
    last_end = -1
    while i < len(ts):
        t = ts[i]
        s, e = t["span"]
        orig = t["original"]
        alts = t["alternatives"]
        # Skip overlaps
        if s < last_end:
            i += 1
            continue
        # Pick first *distinct* alternative (if none distinct, skip)
        chosen = None
        for a in alts:
            if a != orig:
                chosen = a
                break
        if chosen is None:
            i += 1
            continue

        # Append unchanged region
        if cursor < s:
            result_parts.append(text[cursor:s])
            result_parts_marked.append(escape(text[cursor:s]))
        # Apply replacement/insertion
        before = text[s:e]
        result_parts.append(chosen)
        # Highlight change. For insertions (s==e), show inserted mark.
        if s == e and before == "":
            marked = Markup("<mark>") + escape(chosen) + Markup("</mark>")
        else:
            marked = Markup("<mark>") + escape(chosen) + Markup("</mark>")
        result_parts_marked.append(marked)

        cursor = e
        last_end = e
        i += 1

    # Tail
    if cursor < len(text):
        result_parts.append(text[cursor:])
        result_parts_marked.append(escape(text[cursor:]))

    plain_variant = "".join(result_parts)
    highlighted_variant = "".join(str(x) for x in result_parts_marked)
    return plain_variant, highlighted_variant

@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "POST":
        recipient = request.form.get("recipient", "")
        text = request.form.get("text", "")
        custom_block = create_custom_block(text, recipient)
        analysis = evaluate_punctuation_interchangeability(custom_block)
        toggles = analysis["toggles"]
        total_versions = analysis["total_versions"]

        # Apply deterministic, non-overlapping changes for demo
        plain_variant, highlighted_variant = apply_non_overlapping_first_alternative(custom_block, toggles)

        return render_template_string(
            TEMPLATE,
            recipient=recipient,
            text=text,
            custom_block=custom_block,
            total_versions=total_versions,
            toggles=toggles,
            highlighted_variant=highlighted_variant
        )
    return render_template_string(TEMPLATE)

if __name__ == "__main__":
    app.run(debug=True)

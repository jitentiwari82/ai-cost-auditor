import json
from datetime import datetime
from pathlib import Path
from typing import Optional

_HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>AI Cost Auditor — Report</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.0/dist/chart.umd.min.js"></script>
<style>
  :root {
    --bg: #0f1117; --card: #1a1d27; --border: #2d3040;
    --text: #e2e8f0; --muted: #94a3b8; --accent: #6366f1;
    --green: #22c55e; --red: #ef4444; --yellow: #f59e0b; --blue: #3b82f6;
    --orange: #f97316;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { background: var(--bg); color: var(--text); font-family: 'Segoe UI', system-ui, sans-serif; padding: 24px; }
  h1 { font-size: 1.8rem; font-weight: 700; margin-bottom: 4px; }
  .subtitle { color: var(--muted); font-size: 0.9rem; margin-bottom: 32px; }
  .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 16px; margin-bottom: 32px; }
  .card { background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 20px; }
  .card-title { font-size: 0.75rem; text-transform: uppercase; letter-spacing: .08em; color: var(--muted); margin-bottom: 8px; }
  .card-value { font-size: 2rem; font-weight: 700; }
  .card-sub { font-size: 0.8rem; color: var(--muted); margin-top: 4px; }
  .accent { color: var(--accent); }
  .green { color: var(--green); }
  .yellow { color: var(--yellow); }
  .red { color: var(--red); }
  .charts-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(480px, 1fr)); gap: 20px; margin-bottom: 32px; }
  .chart-card { background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 20px; }
  .chart-title { font-size: 1rem; font-weight: 600; margin-bottom: 16px; }
  .chart-wrap { position: relative; height: 260px; }
  table { width: 100%; border-collapse: collapse; font-size: 0.85rem; }
  th { text-align: left; padding: 10px 12px; color: var(--muted); font-weight: 500; border-bottom: 1px solid var(--border); font-size: 0.75rem; text-transform: uppercase; }
  td { padding: 10px 12px; border-bottom: 1px solid var(--border); }
  tr:last-child td { border-bottom: none; }
  tr:hover td { background: rgba(99,102,241,.06); }
  .badge { display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 0.72rem; font-weight: 600; }
  .badge-a  { background: rgba(34,197,94,.15);  color: var(--green); }
  .badge-b  { background: rgba(59,130,246,.15); color: var(--blue); }
  .badge-c  { background: rgba(245,158,11,.15); color: var(--yellow); }
  .badge-df { background: rgba(239,68,68,.15);  color: var(--red); }
  .section-title { font-size: 1.1rem; font-weight: 600; margin-bottom: 16px; }
  .tag { display: inline-block; padding: 2px 8px; border-radius: 6px; font-size: 0.72rem; background: rgba(99,102,241,.15); color: var(--accent); margin-right: 4px; }
  footer { text-align: center; color: var(--muted); font-size: 0.8rem; margin-top: 40px; padding-top: 20px; border-top: 1px solid var(--border); }
</style>
</head>
<body>
<h1>AI Cost Auditor</h1>
<p class="subtitle">Generated @@GENERATED_AT@@ &nbsp;·&nbsp; Last @@DAYS@@ days</p>

<!-- KPI cards -->
<div class="grid">
  <div class="card">
    <div class="card-title">Total Cost</div>
    <div class="card-value accent">$@@TOTAL_COST@@</div>
    <div class="card-sub">Today: <strong>$@@TODAY_COST@@</strong></div>
  </div>
  <div class="card">
    <div class="card-title">API Calls</div>
    <div class="card-value">@@TOTAL_CALLS@@</div>
    <div class="card-sub">Today: <strong>@@TODAY_CALLS@@</strong></div>
  </div>
  <div class="card">
    <div class="card-title">Total Tokens</div>
    <div class="card-value">@@TOTAL_TOKENS_FMT@@</div>
    <div class="card-sub">@@INPUT_TOKENS_FMT@@ in · @@OUTPUT_TOKENS_FMT@@ out</div>
  </div>
  <div class="card">
    <div class="card-title">Avg Quality Score</div>
    <div class="card-value @@QUALITY_COLOR@@">@@AVG_QUALITY@@</div>
    <div class="card-sub">Prompt quality (0-100)</div>
  </div>
  <div class="card">
    <div class="card-title">Cost / 1K tokens</div>
    <div class="card-value">$@@COST_PER_KTOKEN@@</div>
    <div class="card-sub">Effective rate</div>
  </div>
  <div class="card">
    <div class="card-title">Avg Cost / Call</div>
    <div class="card-value">$@@AVG_COST_CALL@@</div>
    <div class="card-sub">Across all providers</div>
  </div>
</div>

<!-- Charts -->
<div class="charts-grid">
  <div class="chart-card">
    <div class="chart-title">Daily Cost (USD)</div>
    <div class="chart-wrap"><canvas id="costChart"></canvas></div>
  </div>
  <div class="chart-card">
    <div class="chart-title">Daily Token Usage</div>
    <div class="chart-wrap"><canvas id="tokenChart"></canvas></div>
  </div>
  <div class="chart-card">
    <div class="chart-title">Cost by Provider</div>
    <div class="chart-wrap"><canvas id="providerChart"></canvas></div>
  </div>
  <div class="chart-card">
    <div class="chart-title">Cost by Model</div>
    <div class="chart-wrap"><canvas id="modelChart"></canvas></div>
  </div>
  <div class="chart-card">
    <div class="chart-title">Prompt Quality Distribution</div>
    <div class="chart-wrap"><canvas id="qualityChart"></canvas></div>
  </div>
  <div class="chart-card">
    <div class="chart-title">Calls per Day</div>
    <div class="chart-wrap"><canvas id="callsChart"></canvas></div>
  </div>
</div>

<!-- Model breakdown table -->
<div class="card" style="margin-bottom:24px;">
  <div class="section-title">Model Breakdown</div>
  <table>
    <thead><tr><th>Provider</th><th>Model</th><th>Calls</th><th>Tokens</th><th>Cost</th><th>Avg Quality</th></tr></thead>
    <tbody id="modelTable">@@MODEL_ROWS@@</tbody>
  </table>
</div>

<!-- Recent calls table -->
<div class="card">
  <div class="section-title">Recent API Calls</div>
  <table>
    <thead><tr><th>Time</th><th>Provider</th><th>Model</th><th>Tokens</th><th>Cost</th><th>Quality</th><th>Prompt (preview)</th></tr></thead>
    <tbody>@@RECENT_ROWS@@</tbody>
  </table>
</div>

<footer>AICostAuditor · open-source Python library · <a href="https://github.com" style="color:var(--accent)">GitHub</a></footer>

<script>
const C = {
  accent: '#6366f1', blue: '#3b82f6', green: '#22c55e',
  yellow: '#f59e0b', orange: '#f97316', red: '#ef4444',
  purple: '#a855f7', cyan: '#06b6d4', pink: '#ec4899',
};
const gridColor = 'rgba(255,255,255,.06)';
const textColor = '#94a3b8';
Chart.defaults.color = textColor;
Chart.defaults.borderColor = gridColor;

const daily = @@JSON_DAILY@@;
const providers = @@JSON_PROVIDERS@@;
const models = @@JSON_MODELS@@;
const quality_hist = @@JSON_QUALITY_HIST@@;

function makeGradient(ctx, color) {
  const g = ctx.createLinearGradient(0, 0, 0, 260);
  g.addColorStop(0, color + '55');
  g.addColorStop(1, color + '00');
  return g;
}

// Cost chart
(function() {
  const ctx = document.getElementById('costChart').getContext('2d');
  new Chart(ctx, {
    type: 'line',
    data: {
      labels: daily.map(d => d.day),
      datasets: [{
        label: 'Cost (USD)', data: daily.map(d => d.cost_usd.toFixed(4)),
        borderColor: C.accent, backgroundColor: makeGradient(ctx, C.accent),
        fill: true, tension: 0.4, pointRadius: 3,
      }]
    },
    options: { responsive: true, maintainAspectRatio: false,
      scales: { y: { grid: { color: gridColor } }, x: { grid: { display: false } } },
      plugins: { legend: { display: false } } }
  });
})();

// Token chart
(function() {
  const ctx = document.getElementById('tokenChart').getContext('2d');
  new Chart(ctx, {
    type: 'bar',
    data: {
      labels: daily.map(d => d.day),
      datasets: [
        { label: 'Input',  data: daily.map(d => d.input_tokens),  backgroundColor: C.blue   + 'bb', stack: 's' },
        { label: 'Output', data: daily.map(d => d.output_tokens), backgroundColor: C.purple + 'bb', stack: 's' },
      ]
    },
    options: { responsive: true, maintainAspectRatio: false,
      scales: { y: { stacked: true, grid: { color: gridColor } }, x: { stacked: true, grid: { display: false } } } }
  });
})();

// Provider pie
(function() {
  const colors = [C.accent, C.blue, C.green, C.yellow, C.orange, C.pink];
  const ctx = document.getElementById('providerChart').getContext('2d');
  new Chart(ctx, {
    type: 'doughnut',
    data: {
      labels: providers.map(p => p.provider),
      datasets: [{ data: providers.map(p => p.cost_usd.toFixed(4)),
        backgroundColor: colors, borderWidth: 0 }]
    },
    options: { responsive: true, maintainAspectRatio: false,
      plugins: { legend: { position: 'right' } } }
  });
})();

// Model bar
(function() {
  const colors = [C.accent, C.blue, C.green, C.yellow, C.orange, C.pink, C.cyan, C.purple];
  const ctx = document.getElementById('modelChart').getContext('2d');
  new Chart(ctx, {
    type: 'bar',
    data: {
      labels: models.map(m => m.model),
      datasets: [{ label: 'Cost (USD)', data: models.map(m => m.cost_usd.toFixed(4)),
        backgroundColor: models.map((_, i) => colors[i % colors.length] + 'cc'), borderRadius: 4 }]
    },
    options: { indexAxis: 'y', responsive: true, maintainAspectRatio: false,
      scales: { x: { grid: { color: gridColor } }, y: { grid: { display: false } } },
      plugins: { legend: { display: false } } }
  });
})();

// Quality histogram
(function() {
  const ctx = document.getElementById('qualityChart').getContext('2d');
  new Chart(ctx, {
    type: 'bar',
    data: {
      labels: quality_hist.labels,
      datasets: [{ label: 'Calls', data: quality_hist.counts,
        backgroundColor: [C.red, C.orange, C.yellow, C.blue, C.green].map(c => c + 'cc'), borderRadius: 4 }]
    },
    options: { responsive: true, maintainAspectRatio: false,
      scales: { y: { grid: { color: gridColor } }, x: { grid: { display: false } } },
      plugins: { legend: { display: false } } }
  });
})();

// Calls per day
(function() {
  const ctx = document.getElementById('callsChart').getContext('2d');
  new Chart(ctx, {
    type: 'bar',
    data: {
      labels: daily.map(d => d.day),
      datasets: [{ label: 'Calls', data: daily.map(d => d.calls),
        backgroundColor: C.cyan + 'cc', borderRadius: 4 }]
    },
    options: { responsive: true, maintainAspectRatio: false,
      scales: { y: { grid: { color: gridColor } }, x: { grid: { display: false } } },
      plugins: { legend: { display: false } } }
  });
})();
</script>
</body>
</html>"""


def _fmt_tokens(n: Optional[int]) -> str:
    if n is None:
        n = 0
    if n >= 1_000_000:
        return f"{n/1_000_000:.2f}M"
    if n >= 1_000:
        return f"{n/1_000:.1f}K"
    return str(n)


def _grade_badge(grade: str) -> str:
    css = "a" if grade.startswith("A") else "b" if grade.startswith("B") else "c" if grade.startswith("C") else "df"
    return f'<span class="badge badge-{css}">{grade}</span>'


def _quality_color(score: float) -> str:
    if score >= 80: return "green"
    if score >= 60: return "yellow"
    return "red"


class ReportGenerator:
    def generate(
        self,
        summary: dict,
        daily_stats: list[dict],
        provider_stats: list[dict],
        model_stats: list[dict],
        recent_records: list,
        output_path: str = "ai_cost_report.html",
        days: int = 30,
    ) -> str:
        p = summary.get("period", {})
        t = summary.get("today", {})

        total_cost = p.get("total_cost_usd") or 0
        today_cost = t.get("total_cost_usd") or 0
        total_calls = p.get("total_calls") or 0
        today_calls = t.get("total_calls") or 0
        total_tokens = p.get("total_tokens") or 0
        input_tokens = p.get("total_input_tokens") or 0
        output_tokens = p.get("total_output_tokens") or 0
        avg_quality = p.get("avg_quality_score") or 0
        avg_cost_call = p.get("avg_cost_per_call") or 0
        cost_per_k = (total_cost / (total_tokens / 1000)) if total_tokens else 0

        quality_hist = self._build_quality_hist(recent_records)
        model_rows = self._build_model_rows(model_stats)
        recent_rows = self._build_recent_rows(recent_records[:50])

        replacements = {
            "@@GENERATED_AT@@": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "@@DAYS@@": str(days),
            "@@TOTAL_COST@@": f"{total_cost:.4f}",
            "@@TODAY_COST@@": f"{today_cost:.4f}",
            "@@TOTAL_CALLS@@": f"{total_calls:,}",
            "@@TODAY_CALLS@@": f"{today_calls:,}",
            "@@TOTAL_TOKENS_FMT@@": _fmt_tokens(total_tokens),
            "@@INPUT_TOKENS_FMT@@": _fmt_tokens(input_tokens),
            "@@OUTPUT_TOKENS_FMT@@": _fmt_tokens(output_tokens),
            "@@AVG_QUALITY@@": f"{avg_quality:.1f}",
            "@@QUALITY_COLOR@@": _quality_color(avg_quality),
            "@@COST_PER_KTOKEN@@": f"{cost_per_k:.6f}",
            "@@AVG_COST_CALL@@": f"{avg_cost_call:.6f}",
            "@@JSON_DAILY@@": json.dumps(daily_stats, default=str),
            "@@JSON_PROVIDERS@@": json.dumps(provider_stats, default=str),
            "@@JSON_MODELS@@": json.dumps(model_stats, default=str),
            "@@JSON_QUALITY_HIST@@": json.dumps(quality_hist),
            "@@MODEL_ROWS@@": model_rows,
            "@@RECENT_ROWS@@": recent_rows,
        }
        html = _HTML_TEMPLATE
        for token, value in replacements.items():
            html = html.replace(token, value)

        Path(output_path).write_text(html, encoding="utf-8")
        return output_path

    @staticmethod
    def _build_quality_hist(records: list) -> dict:
        buckets = {"F (0-49)": 0, "D (50-59)": 0, "C (60-69)": 0, "B (70-79)": 0, "A (80-100)": 0}
        for r in records:
            s = getattr(r, "prompt_quality_score", 0) or 0
            if s < 50:    buckets["F (0-49)"] += 1
            elif s < 60:  buckets["D (50-59)"] += 1
            elif s < 70:  buckets["C (60-69)"] += 1
            elif s < 80:  buckets["B (70-79)"] += 1
            else:         buckets["A (80-100)"] += 1
        return {"labels": list(buckets.keys()), "counts": list(buckets.values())}

    @staticmethod
    def _build_model_rows(model_stats: list[dict]) -> str:
        rows = []
        for m in model_stats:
            quality = m.get("avg_quality") or 0
            from ai_cost_auditor.prompt_analyzer import PromptAnalyzer
            grade = PromptAnalyzer._letter_grade(quality)
            rows.append(
                f"<tr>"
                f"<td><span class='tag'>{m['provider']}</span></td>"
                f"<td>{m['model']}</td>"
                f"<td>{m['calls']:,}</td>"
                f"<td>{_fmt_tokens(m.get('total_tokens'))}</td>"
                f"<td>${m['cost_usd']:.4f}</td>"
                f"<td>{_grade_badge(grade)} {quality:.1f}</td>"
                f"</tr>"
            )
        return "\n".join(rows) if rows else "<tr><td colspan='6' style='color:var(--muted);text-align:center'>No data yet</td></tr>"

    @staticmethod
    def _build_recent_rows(records: list) -> str:
        import json as _json
        rows = []
        for r in records:
            ts = r.timestamp[:16].replace("T", " ")
            prompt_preview = (r.prompt_text[:60] + "…") if len(r.prompt_text) > 60 else r.prompt_text
            prompt_preview = prompt_preview.replace("<", "&lt;").replace(">", "&gt;")
            quality = r.prompt_quality_score or 0
            from ai_cost_auditor.prompt_analyzer import PromptAnalyzer
            grade = PromptAnalyzer._letter_grade(quality)
            rows.append(
                f"<tr>"
                f"<td style='color:var(--muted)'>{ts}</td>"
                f"<td><span class='tag'>{r.provider}</span></td>"
                f"<td>{r.model}</td>"
                f"<td>{_fmt_tokens(r.total_tokens)}</td>"
                f"<td>${r.cost_usd:.6f}</td>"
                f"<td>{_grade_badge(grade)}</td>"
                f"<td style='color:var(--muted);font-size:.8rem'>{prompt_preview}</td>"
                f"</tr>"
            )
        return "\n".join(rows) if rows else "<tr><td colspan='7' style='color:var(--muted);text-align:center'>No calls recorded yet</td></tr>"

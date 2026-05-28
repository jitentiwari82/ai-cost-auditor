"""CLI entry-point: `ai-cost-auditor` or `python -m ai_cost_auditor`."""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="ai-cost-auditor",
        description="AI Cost Auditor — track AI API costs and prompt quality",
    )
    sub = parser.add_subparsers(dest="cmd")

    # stats
    stats_p = sub.add_parser("stats", help="Print usage statistics")
    stats_p.add_argument("--days", type=int, default=7)
    stats_p.add_argument("--db", default="")
    stats_p.add_argument("--json", action="store_true", help="Output as JSON")

    # report
    report_p = sub.add_parser("report", help="Generate HTML report")
    report_p.add_argument("--days", type=int, default=30)
    report_p.add_argument("--out", default="ai_cost_report.html")
    report_p.add_argument("--open", action="store_true", help="Open in browser after generating")
    report_p.add_argument("--db", default="")

    # analyze
    analyze_p = sub.add_parser("analyze", help="Analyze prompt quality from stdin or argument")
    analyze_p.add_argument("prompt", nargs="?", default=None)
    analyze_p.add_argument("--json", action="store_true", help="Output as JSON")

    args = parser.parse_args()

    if args.cmd == "stats":
        _cmd_stats(args)
    elif args.cmd == "report":
        _cmd_report(args)
    elif args.cmd == "analyze":
        _cmd_analyze(args)
    else:
        parser.print_help()


def _cmd_stats(args: argparse.Namespace) -> None:
    from ai_cost_auditor import CostTracker
    tracker = CostTracker(db_path=args.db or None)
    stats = tracker.get_stats(days=args.days)
    p = stats["period"]
    t = stats["today"]
    if getattr(args, "json", False):
        print(json.dumps({
            "days": args.days,
            "total_calls": p["total_calls"] or 0,
            "total_cost": p["total_cost_usd"] or 0.0,
            "total_tokens": p["total_tokens"] or 0,
            "total_input_tokens": p["total_input_tokens"] or 0,
            "total_output_tokens": p["total_output_tokens"] or 0,
            "avg_quality": p["avg_quality_score"] or 0.0,
            "today_calls": t["total_calls"] or 0,
            "today_cost": t["total_cost_usd"] or 0.0,
        }))
        return
    print(f"\nAI Cost Auditor — last {args.days} days")
    print(f"{'─' * 40}")
    print(f"  Calls:        {p['total_calls'] or 0:>10,}")
    print(f"  Input tokens: {p['total_input_tokens'] or 0:>10,}")
    print(f"  Output tokens:{p['total_output_tokens'] or 0:>10,}")
    print(f"  Total tokens: {p['total_tokens'] or 0:>10,}")
    print(f"  Total cost:   ${p['total_cost_usd'] or 0:>10.6f}")
    print(f"  Avg quality:  {p['avg_quality_score'] or 0:>10.1f}/100")
    print(f"\nToday:")
    print(f"  Calls:  {t['total_calls'] or 0:>6,}   Cost: ${t['total_cost_usd'] or 0:.6f}")


def _cmd_report(args: argparse.Namespace) -> None:
    from ai_cost_auditor import CostTracker
    tracker = CostTracker(db_path=args.db or None)
    path = tracker.generate_report(args.out, days=args.days)
    print(f"Report saved: {path}")
    if args.open:
        import webbrowser
        webbrowser.open(f"file://{Path(path).resolve()}")


def _cmd_analyze(args: argparse.Namespace) -> None:
    from ai_cost_auditor import PromptAnalyzer
    analyzer = PromptAnalyzer()
    if args.prompt:
        prompt = args.prompt
    else:
        print("Paste your prompt (Ctrl+D or Ctrl+Z when done):")
        prompt = sys.stdin.read()

    a = analyzer.analyze(prompt)
    if getattr(args, "json", False):
        print(json.dumps({
            "score": a.score,
            "grade": a.grade,
            "token_estimate": a.token_estimate,
            "dimensions": {
                "clarity": a.clarity_score,
                "specificity": a.specificity_score,
                "context": a.context_score,
                "structure": a.structure_score,
                "efficiency": a.efficiency_score,
            },
            "issues": a.issues,
            "suggestions": a.suggestions,
        }))
        return
    filled = int(a.score / 5)
    bar = "#" * filled + "-" * (20 - filled)
    print(f"\nGrade: {a.grade}   Score: {a.score:.1f}/100   [{bar}]")
    print(f"  Clarity:     {a.clarity_score:.1f}/20")
    print(f"  Specificity: {a.specificity_score:.1f}/20")
    print(f"  Context:     {a.context_score:.1f}/20")
    print(f"  Structure:   {a.structure_score:.1f}/20")
    print(f"  Efficiency:  {a.efficiency_score:.1f}/20  (~{a.token_estimate} tokens)")
    if a.issues:
        print("\nIssues:")
        for issue in a.issues:
            print(f"  * {issue}")
    if a.suggestions:
        print("\nSuggestions:")
        for s in a.suggestions:
            print(f"  -> {s}")


if __name__ == "__main__":
    main()

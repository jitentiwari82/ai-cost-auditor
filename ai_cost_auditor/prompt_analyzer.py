import re
from dataclasses import dataclass, field


@dataclass
class PromptAnalysis:
    score: float                  # 0-100 overall
    clarity_score: float          # 0-20
    specificity_score: float      # 0-20
    context_score: float          # 0-20
    structure_score: float        # 0-20
    efficiency_score: float       # 0-20
    issues: list[str] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)
    token_estimate: int = 0
    grade: str = "C"

    def to_dict(self) -> dict:
        return {
            "score": round(self.score, 1),
            "clarity_score": round(self.clarity_score, 1),
            "specificity_score": round(self.specificity_score, 1),
            "context_score": round(self.context_score, 1),
            "structure_score": round(self.structure_score, 1),
            "efficiency_score": round(self.efficiency_score, 1),
            "issues": self.issues,
            "suggestions": self.suggestions,
            "token_estimate": self.token_estimate,
            "grade": self.grade,
        }


_ACTION_VERBS = {
    "write", "create", "generate", "explain", "summarize", "analyze",
    "compare", "list", "describe", "translate", "refactor", "fix",
    "debug", "review", "improve", "convert", "calculate", "find",
    "build", "implement", "design", "suggest", "evaluate", "identify",
    "provide", "give", "show", "tell", "help", "make", "get",
}

_VAGUE_WORDS = {
    "something", "anything", "stuff", "things", "it", "this", "that",
    "good", "better", "nice", "okay", "fine", "some", "few", "many",
}

_FORMAT_KEYWORDS = {
    "json", "markdown", "html", "csv", "xml", "yaml", "table",
    "bullet", "numbered", "list", "paragraph", "code", "format",
    "output", "response", "result", "example", "step", "steps",
}

_CONTEXT_KEYWORDS = {
    "context", "background", "because", "since", "given", "assume",
    "using", "based on", "in the context", "for", "purpose", "goal",
    "requirement", "constraint", "specification", "language", "framework",
}


class PromptAnalyzer:
    def analyze(self, prompt: str) -> PromptAnalysis:
        prompt = prompt.strip()
        token_estimate = max(1, len(prompt) // 4)

        clarity = self._score_clarity(prompt)
        specificity = self._score_specificity(prompt)
        context = self._score_context(prompt)
        structure = self._score_structure(prompt)
        efficiency = self._score_efficiency(prompt, token_estimate)

        score = clarity + specificity + context + structure + efficiency
        issues, suggestions = self._collect_feedback(
            prompt, clarity, specificity, context, structure, efficiency, token_estimate
        )

        grade = self._letter_grade(score)
        return PromptAnalysis(
            score=score,
            clarity_score=clarity,
            specificity_score=specificity,
            context_score=context,
            structure_score=structure,
            efficiency_score=efficiency,
            issues=issues,
            suggestions=suggestions,
            token_estimate=token_estimate,
            grade=grade,
        )

    # ------------------------------------------------------------------ #
    #  Sub-scorers (each 0-20)                                            #
    # ------------------------------------------------------------------ #

    def _score_clarity(self, prompt: str) -> float:
        score = 10.0
        sentences = [s.strip() for s in re.split(r"[.!?]", prompt) if s.strip()]
        if not sentences:
            return 0.0

        first_words = prompt.lower().split()[:3]
        if any(w in _ACTION_VERBS for w in first_words):
            score += 5

        vague_count = sum(1 for w in prompt.lower().split() if w in _VAGUE_WORDS)
        score -= min(vague_count * 1.5, 8)

        # ends with question mark or period — indicates complete thought
        if prompt[-1] in ".?!":
            score += 2

        avg_len = sum(len(s.split()) for s in sentences) / len(sentences)
        if avg_len > 50:
            score -= 3  # overly long sentences hurt clarity

        return max(0.0, min(20.0, score))

    def _score_specificity(self, prompt: str) -> float:
        score = 8.0
        words = prompt.lower().split()
        text = prompt.lower()

        # numbers/quantities
        if re.search(r"\b\d+\b", prompt):
            score += 4

        # named technologies / proper nouns (capitalized non-first words)
        proper_nouns = re.findall(r"(?<!\. )\b[A-Z][a-z]+\b", prompt[1:])
        score += min(len(set(proper_nouns)) * 1.5, 5)

        # constraints / requirements language
        if any(kw in text for kw in ["must", "should", "require", "only", "exactly", "at least", "maximum", "minimum"]):
            score += 2

        # vague words penalize
        vague = sum(1 for w in words if w in _VAGUE_WORDS)
        score -= min(vague * 1.5, 5)

        return max(0.0, min(20.0, score))

    def _score_context(self, prompt: str) -> float:
        score = 5.0
        text = prompt.lower()
        word_count = len(prompt.split())

        # context keywords
        hits = sum(1 for kw in _CONTEXT_KEYWORDS if kw in text)
        score += min(hits * 2, 8)

        # format / output specification
        fmt_hits = sum(1 for kw in _FORMAT_KEYWORDS if kw in text)
        score += min(fmt_hits * 1.5, 5)

        # examples in the prompt
        if re.search(r"(for example|e\.g\.|such as|like:|example:)", text):
            score += 3

        # very short prompts lack context
        if word_count < 10:
            score -= 4

        return max(0.0, min(20.0, score))

    def _score_structure(self, prompt: str) -> float:
        score = 8.0

        # bullet / numbered list
        if re.search(r"^\s*[-•*]\s", prompt, re.MULTILINE):
            score += 5
        if re.search(r"^\s*\d+[.)]\s", prompt, re.MULTILINE):
            score += 4

        # sections / headers
        if re.search(r"^#{1,3}\s", prompt, re.MULTILINE) or re.search(r"^[A-Z][^:]{1,30}:\s*$", prompt, re.MULTILINE):
            score += 3

        # code blocks
        if "```" in prompt or "`" in prompt:
            score += 2

        # very single-line blob with no paragraphs
        if "\n" not in prompt and len(prompt.split()) > 80:
            score -= 4

        return max(0.0, min(20.0, score))

    def _score_efficiency(self, prompt: str, token_estimate: int) -> float:
        # Sweet spot: 20-500 tokens.  Penalise too short or bloated.
        if token_estimate < 5:
            return 2.0
        if token_estimate < 10:
            return 8.0
        if token_estimate <= 500:
            return 20.0
        if token_estimate <= 1000:
            return 15.0
        if token_estimate <= 2000:
            return 10.0
        return 6.0

    # ------------------------------------------------------------------ #
    #  Feedback                                                           #
    # ------------------------------------------------------------------ #

    def _collect_feedback(
        self, prompt, clarity, specificity, context, structure, efficiency, token_estimate
    ) -> tuple[list[str], list[str]]:
        issues: list[str] = []
        suggestions: list[str] = []
        text = prompt.lower()
        words = prompt.split()

        if clarity < 10:
            issues.append("Prompt lacks a clear action verb or intent")
            suggestions.append("Start with a direct action verb (e.g., 'Write', 'Explain', 'Analyze')")

        if specificity < 10:
            issues.append("Prompt is too vague or generic")
            suggestions.append("Add specific constraints: names, numbers, scope, or requirements")

        if context < 8:
            issues.append("Missing context or background information")
            suggestions.append("Include relevant context: tech stack, language, use-case, or examples")

        if structure < 8 and len(words) > 50:
            issues.append("Long prompt lacks structure")
            suggestions.append("Use bullet points or numbered lists to organise multi-part requests")

        if token_estimate < 10:
            issues.append("Prompt is too short — likely missing key information")
            suggestions.append("Expand the prompt with what you want, the constraints, and expected output")

        if token_estimate > 2000:
            issues.append("Prompt is very long — consider splitting into smaller requests")
            suggestions.append("Break this into 2-3 focused prompts for better, more accurate responses")

        vague_found = [w for w in words if w.lower() in _VAGUE_WORDS]
        if len(vague_found) > 3:
            issues.append(f"Too many vague words: {', '.join(set(vague_found[:5]))}")
            suggestions.append("Replace vague words with precise language")

        fmt_hits = sum(1 for kw in _FORMAT_KEYWORDS if kw in text)
        if fmt_hits == 0 and len(words) > 20:
            suggestions.append("Specify the desired output format (e.g., 'Respond in JSON', 'Use bullet points')")

        return issues, suggestions

    @staticmethod
    def _letter_grade(score: float) -> str:
        if score >= 90: return "A+"
        if score >= 80: return "A"
        if score >= 70: return "B"
        if score >= 60: return "C"
        if score >= 50: return "D"
        return "F"

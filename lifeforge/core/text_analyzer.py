"""Text analysis, spelling, summarization, and translation helpers."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List


@dataclass
class SpellingIssue:
    """One spelling or grammar issue detected in text."""

    message: str
    offset: int
    length: int
    replacements: List[str] = field(default_factory=list)
    context: str = ""
    language: str = "en"


class TextAnalyzer:
    """Optional dependency wrapper for language analysis features."""

    def check_spelling(self, text: str) -> List[SpellingIssue]:
        """Run English and Chinese checks where libraries are available."""

        issues: List[SpellingIssue] = []
        stripped = text.strip()
        if not stripped:
            return issues
        issues.extend(self._check_english(text))
        issues.extend(self._check_chinese(text))
        return sorted(issues, key=lambda issue: issue.offset)

    def _check_english(self, text: str) -> List[SpellingIssue]:
        """Run LanguageTool English analysis."""

        try:
            import language_tool_python  # type: ignore
        except ImportError:
            return [
                SpellingIssue(
                    message="LanguageTool is not installed; English spell-check is unavailable.",
                    offset=0,
                    length=0,
                    language="en",
                )
            ]

        try:
            tool = language_tool_python.LanguageTool("en-US")
            matches = tool.check(text)
        except Exception as exc:
            return [SpellingIssue(message=f"LanguageTool failed: {exc}", offset=0, length=0, language="en")]

        return [
            SpellingIssue(
                message=match.message,
                offset=int(match.offset),
                length=int(match.errorLength),
                replacements=list(match.replacements[:5]),
                context=match.context,
                language="en",
            )
            for match in matches
        ]

    def _check_chinese(self, text: str) -> List[SpellingIssue]:
        """Run pycorrector on Chinese text when available."""

        if not re.search(r"[\u4e00-\u9fff]", text):
            return []
        try:
            import pycorrector  # type: ignore
        except ImportError:
            return [
                SpellingIssue(
                    message="pycorrector is not installed; Chinese correction is unavailable.",
                    offset=0,
                    length=0,
                    language="zh",
                )
            ]

        try:
            corrected, details = pycorrector.correct(text)
        except Exception as exc:
            return [SpellingIssue(message=f"pycorrector failed: {exc}", offset=0, length=0, language="zh")]

        issues: List[SpellingIssue] = []
        for detail in details:
            try:
                original, replacement, begin, end = detail[:4]
                issues.append(
                    SpellingIssue(
                        message=f"Possible Chinese correction: {original} -> {replacement}",
                        offset=int(begin),
                        length=max(1, int(end) - int(begin)),
                        replacements=[str(replacement)],
                        context=str(original),
                        language="zh",
                    )
                )
            except Exception:
                continue
        if corrected == text and not issues:
            return []
        return issues

    def summarize(self, text: str, sentence_count: int = 6) -> str:
        """Generate a concise extractive summary using Sumy LSA."""

        cleaned = text.strip()
        if not cleaned:
            return ""
        sentence_count = max(5, min(7, sentence_count))
        try:
            from sumy.nlp.stemmers import Stemmer  # type: ignore
            from sumy.nlp.tokenizers import Tokenizer  # type: ignore
            from sumy.parsers.plaintext import PlaintextParser  # type: ignore
            from sumy.summarizers.lsa import LsaSummarizer  # type: ignore
            from sumy.utils import get_stop_words  # type: ignore
        except ImportError as exc:
            raise RuntimeError("Sumy is required for summarization.") from exc

        try:
            parser = PlaintextParser.from_string(cleaned, Tokenizer("english"))
            stemmer = Stemmer("english")
            summarizer = LsaSummarizer(stemmer)
            summarizer.stop_words = get_stop_words("english")
            sentences = summarizer(parser.document, sentence_count)
            summary = " ".join(str(sentence) for sentence in sentences).strip()
            return summary or self._fallback_summary(cleaned, sentence_count)
        except Exception:
            return self._fallback_summary(cleaned, sentence_count)

    def _fallback_summary(self, text: str, sentence_count: int) -> str:
        """Simple sentence extraction fallback when Sumy cannot tokenize."""

        sentences = re.findall(r".+?(?:[.!?。！？]+|$)", text, flags=re.S)
        return " ".join(sentence.strip() for sentence in sentences[:sentence_count] if sentence.strip())

    def translate(self, text: str, target: str = "zh-CN", source: str = "auto") -> str:
        """Translate text with deep-translator's GoogleTranslator."""

        cleaned = text.strip()
        if not cleaned:
            return ""
        try:
            from deep_translator import GoogleTranslator  # type: ignore
        except ImportError as exc:
            raise RuntimeError("deep-translator is required for translation.") from exc

        try:
            return GoogleTranslator(source=source, target=target).translate(cleaned)
        except Exception as exc:
            raise RuntimeError(f"Translation failed: {exc}") from exc

"""
nlu.py — Enhanced Natural Language Understanding Service
=========================================================

Uses a broad keyword + phrase matching approach so that any natural way
a student might ask a college question is captured correctly. If still
uncertain, gives a helpful fallback instead of immediately transferring.
"""

import re
from typing import Dict, List, Optional, Tuple
import logging
from sqlalchemy.future import select

from app.db import AsyncSessionLocal
from app.models import FAQ
from app.config import settings

logger = logging.getLogger(__name__)


class NLUService:
    def __init__(self):
        # ── INTENT PATTERNS ────────────────────────────────────────────────────
        # Each intent has:
        #   keywords : word/phrase substrings that signal this intent
        #   phrases  : full phrase patterns (checked with regex word boundaries)
        #   hindi_keywords: transliterated Hindi/Marathi equivalents
        self.intent_patterns = {
            "admission": {
                "keywords": [
                    "admission", "admissions", "apply", "application", "applications",
                    "enroll", "enrollment", "join", "entry", "entrance", "register",
                    "registration", "requirement", "requirements", "eligibility",
                    "eligible", "criteria", "qualify", "qualification", "merit",
                    "cutoff", "cut-off", "cut off", "selection", "intake",
                    "how to get in", "how to join", "how can i join", "get admitted",
                    "take admission", "process of admission", "admission process",
                    "how do i apply", "how to apply", "documents needed",
                    "what do i need", "age limit", "percentage required",
                    "minimum marks", "marks required",
                ],
                "hindi_keywords": [
                    "pravesh", "dakhila", "avedan", "admission", "bharti",
                    "yogyata", "patrta", "niyam", "criteria",
                ],
                "confidence_threshold": 0.5,
            },
            "fees": {
                "keywords": [
                    "fee", "fees", "tuition", "cost", "costs", "price", "pricing",
                    "charges", "charge", "payment", "pay", "money", "amount",
                    "how much", "annual fee", "semester fee", "total fee",
                    "fee structure", "fee details", "fee payment", "installment",
                    "what is the fee", "how much does it cost", "expensive",
                    "affordable", "budget", "rupee", "rupees", "rs ",
                ],
                "hindi_keywords": [
                    "fees", "shulk", "paise", "rupaye", "kharch",
                    "kitna paisa", "bhar", "bhugtan",
                ],
                "confidence_threshold": 0.5,
            },
            "timings": {
                "keywords": [
                    "time", "timings", "hours", "schedule", "when", "open",
                    "opening", "close", "closing", "closed", "timing",
                    "working hours", "office hours", "college hours",
                    "what time", "office timing", "what are the hours",
                    "when does it open", "when does it close",
                    "monday", "tuesday", "wednesday", "thursday", "friday",
                    "saturday", "sunday", "weekend", "weekday",
                    "morning", "afternoon", "evening",
                ],
                "hindi_keywords": [
                    "samay", "time", "ghante", "kab", "khula", "band",
                    "kab khulta", "kab banta",
                ],
                "confidence_threshold": 0.5,
            },
            "location": {
                "keywords": [
                    "where", "location", "address", "place", "campus",
                    "building", "directions", "direction", "map", "situated",
                    "located", "how to reach", "how to get there", "how do i get",
                    "near", "nearest", "landmark", "pin code", "pincode",
                    "area", "city", "road", "street", "district",
                ],
                "hindi_keywords": [
                    "kahan", "kahan hai", "jagah", "pata", "sthan", "campus",
                    "imarat", "kaise pahunche", "rasta",
                ],
                "confidence_threshold": 0.5,
            },
            "courses": {
                "keywords": [
                    "course", "courses", "program", "programs", "programme",
                    "programmes", "degree", "degrees", "diploma", "diplomas",
                    "study", "branch", "branches", "stream", "streams",
                    "subject", "subjects", "engineering", "computer", "mechanical",
                    "electrical", "civil", "information technology",
                    "mba", "mca", "bca", "bsc", "btech", "b.tech", "mtech",
                    "what courses", "which courses", "available courses",
                    "departments", "department", "specialization",
                ],
                "hindi_keywords": [
                    "course", "pathyakram", "vishay", "degree", "padhai",
                    "kya padhate", "course kya hai",
                ],
                "confidence_threshold": 0.5,
            },
            "facilities": {
                "keywords": [
                    "facilities", "facility", "library", "labs", "laboratory",
                    "canteen", "sports", "gym", "gymnasium", "cafeteria",
                    "computer lab", "wifi", "internet", "auditorium",
                    "medical", "health", "infrastructure",
                ],
                "hindi_keywords": [
                    "suvidha", "pustakalay", "lab", "khel", "vyayamshala",
                ],
                "confidence_threshold": 0.5,
            },
            "placements": {
                "keywords": [
                    "placement", "placements", "job", "jobs", "internship",
                    "internships", "company", "companies", "recruitment",
                    "salary", "package", "lpa", "ctc", "offer", "campus drive",
                    "placement record", "placement rate", "highest package",
                    "average package", "career", "employment", "hire",
                ],
                "hindi_keywords": [
                    "naukri", "rozgar", "job", "placement", "kampani",
                ],
                "confidence_threshold": 0.5,
            },
            "contact": {
                "keywords": [
                    "contact", "phone", "number", "email", "call", "reach",
                    "connect", "talk", "speak", "helpline", "enquiry",
                    "inquiry", "get in touch", "phone number", "contact number",
                    "email address", "how can i contact", "how do i reach",
                ],
                "hindi_keywords": [
                    "sampark", "phone", "baat", "milna", "number kya",
                ],
                "confidence_threshold": 0.5,
            },
            "hostel": {
                "keywords": [
                    "hostel", "accommodation", "room", "stay", "mess", "boarding",
                    "dormitory", "pg", "paying guest", "residential",
                    "boys hostel", "girls hostel", "food",
                    "hostel facility", "hostel accommodation", "hostel available",
                    "hostel fees", "hostel room",
                ],
                "hindi_keywords": [
                    "hostel", "kamra", "rahna", "rukhna", "khana", "rehne ki",
                ],
                "confidence_threshold": 0.5,
            },
            "transport": {
                "keywords": [
                    "transport", "transportation", "bus", "buses", "commute",
                    "parking", "vehicle", "pick up", "pickup", "drop",
                    "college bus", "bus route", "bus facility",
                ],
                "hindi_keywords": [
                    "bus", "yatayat", "gadi", "safar", "gaadi",
                ],
                "confidence_threshold": 0.5,
            },
            "results": {
                "keywords": [
                    "result", "results", "marks", "grades", "grade",
                    "exam", "examination", "score", "scorecard", "marksheet",
                    "how to check result", "where to see result",
                ],
                "hindi_keywords": [
                    "parinam", "result", "number", "ank", "pariksha",
                ],
                "confidence_threshold": 0.5,
            },
            "scholarship": {
                "keywords": [
                    "scholarship", "scholarships", "financial aid", "grant",
                    "waiver", "concession", "discount", "free seat",
                    "government scholarship", "merit scholarship",
                    "scholarship available", "grant available",
                    "financial assistance", "fee waiver", "mahadbt",
                ],
                "hindi_keywords": [
                    "chhatravritti", "scholarship", "chhoot", "mafi",
                ],
                "confidence_threshold": 0.5,
            },
        }

        self.greeting_patterns = [
            r"\b(hi|hello|hey|good morning|good afternoon|good evening|namaste|namaskar|howdy)\b",
        ]
        self.question_patterns = [
            r"\b(what|when|where|how|why|can|could|would|will|is|are|do|does|tell|explain|info|information)\b",
        ]

        # Generic fallback answer when nothing matches — still helpful
        self._fallback_template = (
            "I'm here to help with questions about {college}! "
            "You can ask me about admissions, courses, fees, office hours, "
            "location, placements, hostel, or transport. "
            "What would you like to know?"
        )

    # ── PUBLIC METHOD ──────────────────────────────────────────────────────────

    async def predict_intent(self, text: str, language_code: str = "en-US") -> Dict:
        """Predict intent from user text with graceful fallback."""
        try:
            text_lower = text.lower().strip()

            # Greeting check
            if self._is_greeting(text_lower) and len(text_lower.split()) <= 5:
                greeting_response = await self._get_greeting_response(language_code)
                return {
                    "intent": "greeting",
                    "confidence": 0.95,
                    "answer": greeting_response,
                    "should_transfer": False,
                    "language_detected": language_code,
                }

            best_intent, confidence = await self._find_best_intent(text_lower, language_code)

            if confidence >= 0.5:
                answer = await self._get_faq_answer(best_intent, language_code)
                if answer:
                    logger.info(f"[NLU] intent={best_intent} conf={confidence:.2f} matched")
                    return {
                        "intent": best_intent,
                        "confidence": confidence,
                        "answer": answer,
                        "should_transfer": False,
                        "language_detected": language_code,
                        "raw_response": {"matched_keywords": self._get_matched_keywords(text_lower, best_intent)},
                    }
                else:
                    logger.info(f"[NLU] intent={best_intent} matched but no FAQ in DB — using fallback")

            # ── Graceful fallback: NEVER transfer immediately ──────────────────
            # Give a helpful "I can help with..." response instead of dumping
            # the caller to a human agent for simple questions.
            logger.info(f"[NLU] intent=unknown for text={text!r} — using helpful fallback")
            fallback = self._fallback_template.format(college=settings.COLLEGE_NAME)
            return {
                "intent": "unknown",
                "confidence": 0.0,
                "answer": fallback,
                "should_transfer": False,   # ← key change: don't transfer
                "language_detected": language_code,
                "raw_response": {"original_text": text},
            }

        except Exception as e:
            logger.error(f"Error in NLU prediction: {str(e)}")
            return {
                "intent": "error",
                "confidence": 0.0,
                "answer": "I'm sorry, I encountered a technical issue. Please try again.",
                "should_transfer": False,
                "language_detected": language_code,
                "raw_response": {"error": str(e)},
            }

    # ── PRIVATE HELPERS ────────────────────────────────────────────────────────

    async def _find_best_intent(self, text: str, language_code: str) -> Tuple[str, float]:
        best_intent = "unknown"
        best_score = 0.0

        for intent, config in self.intent_patterns.items():
            score = self._calculate_intent_score(text, config, language_code)
            if score > best_score and score >= config["confidence_threshold"]:
                best_score = score
                best_intent = intent

        return best_intent, best_score

    def _calculate_intent_score(self, text: str, config: Dict, language_code: str) -> float:
        keywords = list(config["keywords"])

        if language_code.startswith("hi") or language_code.startswith("mr"):
            keywords.extend(config.get("hindi_keywords", []))

        matched_keywords = [kw for kw in keywords if kw.lower() in text]
        matches = len(set(matched_keywords))

        if matches == 0:
            return 0.0

        # Scoring: even 1 match is enough to classify
        if matches == 1:
            base_score = 0.72
        elif matches == 2:
            base_score = 0.85
        else:
            base_score = 0.92

        question_boost = 0.08 if self._has_question_pattern(text) else 0.0
        return min(base_score + question_boost, 1.0)

    def _get_matched_keywords(self, text: str, intent: str) -> List[str]:
        if intent not in self.intent_patterns:
            return []
        config = self.intent_patterns[intent]
        keywords = list(config["keywords"]) + list(config.get("hindi_keywords", []))
        return [kw for kw in keywords if kw.lower() in text]

    def _is_greeting(self, text: str) -> bool:
        for pattern in self.greeting_patterns:
            if re.search(pattern, text, re.IGNORECASE):
                return True
        return False

    def _has_question_pattern(self, text: str) -> bool:
        for pattern in self.question_patterns:
            if re.search(pattern, text, re.IGNORECASE):
                return True
        return False

    async def _get_faq_answer(self, intent: str, language_code: str = "en-US") -> Optional[str]:
        try:
            lang = language_code.split("-")[0]
            async with AsyncSessionLocal() as session:
                q = select(FAQ).where(FAQ.intent == intent, FAQ.language == lang, FAQ.is_active == True)
                result = await session.execute(q)
                faq = result.scalars().first()

                if not faq and lang != "en":
                    q = select(FAQ).where(FAQ.intent == intent, FAQ.language == "en", FAQ.is_active == True)
                    result = await session.execute(q)
                    faq = result.scalars().first()

                return faq.answer if faq else None

        except Exception as e:
            logger.error(f"Error fetching FAQ answer: {str(e)}")
            return None

    async def _get_greeting_response(self, language_code: str = "en-US") -> str:
        greetings = {
            "en": (
                f"Hello! Welcome to {settings.COLLEGE_NAME}. I'm COLLEXA, your AI assistant. "
                "How can I help you today? You can ask me about admissions, fees, courses, "
                "office hours, location, or placements."
            ),
            "hi": (
                f"Namaste! {settings.COLLEGE_NAME} mein aapka swagat hai. "
                "Main COLLEXA hoon, aapka AI sahayak. Aaj main aapki kaise madad kar sakta hoon?"
            ),
            "mr": (
                f"Namaskar! {settings.COLLEGE_NAME} madhye aaple swagat aahe. "
                "Mi COLLEXA aahe, tumcha AI sahayak. Aaj mi tumchi kashi madat karu shakto?"
            ),
        }
        lang = language_code.split("-")[0]
        return greetings.get(lang, greetings["en"])


# Initialize NLU service
nlu_service = NLUService()

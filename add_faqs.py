"""
add_faqs.py — Add additional college FAQs to the database.
Existing FAQs are NOT overwritten (checked by intent + language).
"""
import asyncio
import sys
from pathlib import Path

# Ensure app imports work
sys.path.insert(0, str(Path(__file__).parent))

from app.db import AsyncSessionLocal, init_models
from app.models import FAQ
from app.config import settings
from sqlalchemy.future import select


NEW_FAQS = [
    # ── Facilities ────────────────────────────────────────────────
    {
        "intent": "facilities",
        "question": "What facilities does the college have?",
        "answer": (
            f"{settings.COLLEGE_NAME} has a well-equipped library with over 20,000 books and journals, "
            f"modern computer labs with high-speed internet, science and engineering laboratories, "
            f"a sports ground with indoor and outdoor facilities, a canteen, seminar halls, "
            f"and a dedicated placement cell. We also have Wi-Fi across the campus."
        ),
        "language": "en",
        "keywords": ["facilities", "facility", "library", "lab", "laboratory", "canteen", "sports", "wifi", "internet", "infrastructure"],
    },
    # ── Faculty ───────────────────────────────────────────────────
    {
        "intent": "faculty",
        "question": "Tell me about the faculty and teachers.",
        "answer": (
            f"{settings.COLLEGE_NAME} has highly qualified and experienced faculty members. "
            f"Our professors hold Ph.D. and Master's degrees from reputed universities. "
            f"The student-to-teacher ratio is maintained to ensure personalized attention. "
            f"Faculty members are actively involved in research and industry collaboration."
        ),
        "language": "en",
        "keywords": ["teacher", "teachers", "faculty", "professor", "staff", "instructor", "teaching"],
    },
    # ── Results ───────────────────────────────────────────────────
    {
        "intent": "results",
        "question": "How can I check my exam results?",
        "answer": (
            f"Exam results are published on the university website and also displayed on the college notice board. "
            f"You can check results online through the university portal. "
            f"For any queries regarding results, please contact the examination cell during {settings.OFFICE_HOURS} "
            f"or call {settings.COLLEGE_PHONE}."
        ),
        "language": "en",
        "keywords": ["result", "results", "marks", "grades", "exam", "examination", "score", "marksheet"],
    },
    # ── Contact ───────────────────────────────────────────────────
    {
        "intent": "contact",
        "question": "How can I contact the college?",
        "answer": (
            f"You can reach {settings.COLLEGE_NAME} by calling {settings.COLLEGE_PHONE}. "
            f"Our office is open during {settings.OFFICE_HOURS}. "
            f"You can also visit the campus in person or send an email through our website."
        ),
        "language": "en",
        "keywords": ["contact", "phone", "email", "call", "reach", "connect", "talk", "number"],
    },
    # ── Placements ────────────────────────────────────────────────
    {
        "intent": "placements",
        "question": "What about placements and job opportunities?",
        "answer": (
            f"{settings.COLLEGE_NAME} has an active Training and Placement Cell that works throughout the year. "
            f"Top companies like TCS, Infosys, Wipro, Cognizant, and many more visit our campus for recruitment. "
            f"We also provide pre-placement training, resume building, and mock interview sessions. "
            f"The average placement rate is above 80%."
        ),
        "language": "en",
        "keywords": ["placement", "placements", "job", "jobs", "internship", "company", "companies", "recruitment", "salary", "package", "career"],
    },
    # ── Scholarships ──────────────────────────────────────────────
    {
        "intent": "scholarships",
        "question": "Are scholarships available?",
        "answer": (
            f"Yes, {settings.COLLEGE_NAME} offers various scholarships for meritorious and economically weaker students. "
            f"Government scholarships like Rajarshi Shahu Maharaj Scholarship, EBC scholarship, and "
            f"minority scholarships are available. The college also has its own merit-based fee concession programs. "
            f"Contact the scholarship cell during {settings.OFFICE_HOURS} for details."
        ),
        "language": "en",
        "keywords": ["scholarship", "scholarships", "financial aid", "waiver", "concession", "discount", "free", "merit"],
    },
    # ── Hostel ────────────────────────────────────────────────────
    {
        "intent": "hostel",
        "question": "Does the college have hostel facilities?",
        "answer": (
            f"{settings.COLLEGE_NAME} provides separate hostel facilities for boys and girls. "
            f"Hostels are located near the campus with mess facility, Wi-Fi, 24/7 security, "
            f"and common study rooms. Hostel admission is on a first-come, first-served basis. "
            f"Contact {settings.COLLEGE_PHONE} for hostel availability and fees."
        ),
        "language": "en",
        "keywords": ["hostel", "accommodation", "room", "stay", "mess", "boarding", "pg", "living"],
    },
    # ── Transport ─────────────────────────────────────────────────
    {
        "intent": "transport",
        "question": "Does the college have a bus or transport facility?",
        "answer": (
            f"{settings.COLLEGE_NAME} provides bus transport services covering major routes in and around the city. "
            f"Bus passes are available at the transport office. The college also has a dedicated parking area "
            f"for students and staff who use their own vehicles."
        ),
        "language": "en",
        "keywords": ["transport", "transportation", "bus", "commute", "parking", "vehicle", "travel"],
    },
    # ── Attendance ────────────────────────────────────────────────
    {
        "intent": "attendance",
        "question": "What is the attendance requirement?",
        "answer": (
            f"Students are required to maintain a minimum of 75% attendance in each subject to be eligible for exams. "
            f"Attendance is tracked daily and parents are informed if attendance falls below the required level. "
            f"Medical leave with valid certificates is considered separately."
        ),
        "language": "en",
        "keywords": ["attendance", "absent", "leave", "present", "minimum", "percentage"],
    },
    # ── Dress Code ────────────────────────────────────────────────
    {
        "intent": "dress_code",
        "question": "Is there a dress code or uniform?",
        "answer": (
            f"Yes, {settings.COLLEGE_NAME} has a prescribed dress code. Students are expected to wear the college "
            f"uniform on all working days. ID cards must be worn at all times on campus. "
            f"Details about the uniform are provided at the time of admission."
        ),
        "language": "en",
        "keywords": ["dress", "dress code", "uniform", "clothes", "wear", "casuals", "id card"],
    },
    # ── Extracurriculars ──────────────────────────────────────────
    {
        "intent": "extracurriculars",
        "question": "What clubs and events does the college have?",
        "answer": (
            f"{settings.COLLEGE_NAME} has various student clubs including technical clubs, cultural clubs, "
            f"sports committees, NSS, and a student council. We organize annual festivals, tech fests, "
            f"cultural events, sports competitions, workshops, and guest lectures throughout the year. "
            f"Students are encouraged to participate in all extracurricular activities."
        ),
        "language": "en",
        "keywords": ["club", "clubs", "society", "fest", "festival", "event", "events", "cultural", "nss", "activities"],
    },
    # ── Exams ─────────────────────────────────────────────────────
    {
        "intent": "exams",
        "question": "When are the exams held?",
        "answer": (
            f"Internal exams are conducted at the end of each unit or mid-semester as per the academic calendar. "
            f"University semester exams are held in May/June and November/December. "
            f"The exam schedule is published on the notice board and college website well in advance."
        ),
        "language": "en",
        "keywords": ["exam", "exams", "examination", "mid-term", "midsem", "semester", "schedule", "datesheet", "paper", "test"],
    },
    # ── Documents ─────────────────────────────────────────────────
    {
        "intent": "documents",
        "question": "What documents are required for admission?",
        "answer": (
            f"For admission to {settings.COLLEGE_NAME}, you need: 10th and 12th mark sheets, "
            f"transfer certificate (TC), migration certificate, caste certificate (if applicable), "
            f"income certificate, Aadhaar card, passport-size photographs, and entrance exam scorecard. "
            f"Please bring original documents along with 2 sets of photocopies."
        ),
        "language": "en",
        "keywords": ["document", "documents", "certificate", "certificates", "marksheet", "proof", "id", "aadhaar", "tc"],
    },
    # ── Alumni ────────────────────────────────────────────────────
    {
        "intent": "alumni",
        "question": "Tell me about the alumni network.",
        "answer": (
            f"{settings.COLLEGE_NAME} has a strong alumni network with graduates working at top companies "
            f"and organizations across India and abroad. The alumni association organizes regular meetups, "
            f"mentorship programs, and networking events to help current students."
        ),
        "language": "en",
        "keywords": ["alumni", "graduate", "graduates", "network", "past student", "senior"],
    },
    # ── Complaint ─────────────────────────────────────────────────
    {
        "intent": "complaint",
        "question": "How do I file a complaint or get help?",
        "answer": (
            f"If you have any complaint or need support, you can visit the student grievance cell "
            f"during {settings.OFFICE_HOURS}. You can also reach us at {settings.COLLEGE_PHONE}. "
            f"We take all student concerns seriously and address them promptly."
        ),
        "language": "en",
        "keywords": ["complaint", "problem", "issue", "trouble", "help", "support", "grievance"],
    },
]


async def main():
    await init_models()

    added = 0
    skipped = 0

    async with AsyncSessionLocal() as session:
        for faq in NEW_FAQS:
            result = await session.execute(
                select(FAQ).where(
                    FAQ.intent == faq["intent"],
                    FAQ.language == faq["language"],
                )
            )
            existing = result.scalars().first()
            if existing:
                print(f"  ⏭  {faq['intent']:20s} — already exists (keeping old)")
                skipped += 1
            else:
                session.add(FAQ(**faq))
                print(f"  ✅ {faq['intent']:20s} — ADDED")
                added += 1
        await session.commit()

    print(f"\nDone! Added {added}, skipped {skipped} (already existed)")

    # Show total count
    async with AsyncSessionLocal() as session:
        result = await session.execute(select(FAQ))
        all_faqs = result.scalars().all()
        print(f"Total FAQs in database: {len(all_faqs)}")
        for f in all_faqs:
            print(f"  • [{f.language}] {f.intent:20s} — {f.question[:50]}...")


if __name__ == "__main__":
    asyncio.run(main())

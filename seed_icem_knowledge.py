"""
seed_icem_knowledge.py
Replaces all generic FAQ entries with real, detailed ICEM data scraped from indiraicem.ac.in
Run: python seed_icem_knowledge.py
"""

import asyncio
import sys
sys.path.insert(0, '.')

from app.db import AsyncSessionLocal, engine
from app.models import FAQ, Base
from sqlalchemy.future import select
from sqlalchemy import delete
import logging

logging.disable(logging.WARNING)

# ── COMPREHENSIVE ICEM KNOWLEDGE BASE ─────────────────────────────────────────

ICEM_FAQS = [
    # ── ADMISSION ───────────────────────────────────────────────────────────────
    {
        "intent": "admission",
        "language": "en",
        "question": "How to get admission at ICEM?",
        "answer": (
            "Admissions at Indira College of Engineering and Management, ICEM Pune, are open for 2025-26! "
            "For First Year B.Tech engineering programs, admission is through MHT-CET or JEE Main scores. "
            "For Direct Second Year or lateral entry, you need a diploma in the relevant field. "
            "For MBA, you need a graduation degree and scores from CAT, MAT, CMAT, or MHT-CET MBA. "
            "For MCA, you need a B.Sc or BCA or B.Tech degree. "
            "Merit lists for 2025-26 are published on the college website at indiraicem.ac.in. "
            "You can contact the Admissions office: First Year Engineering - Prof. Ashwin Dharme at 7720010705 or 7720010706, "
            "email ashwin.dharme@indiraicem.ac.in. "
            "You can also give a missed call to our toll-free helpline 1800 267 1999 and our team will call you back. "
            "General admissions email: admissions@indiraicem.ac.in."
        ),
    },
    {
        "intent": "admission",
        "language": "hi",
        "question": "ICEM mein admission kaise milega?",
        "answer": (
            "ICEM Pune mein 2025-26 ke liye admissions khule hain! "
            "Pehle saal B.Tech ke liye MHT-CET ya JEE Main score chahiye. "
            "MBA ke liye graduation ke baad CAT, MAT, ya CMAT score chahiye. "
            "MCA ke liye BCA, B.Sc ya B.Tech degree chahiye. "
            "Jyada jaankari ke liye 1800 267 1999 par missed call dijiye - hamari team call karegi. "
            "Ya email karo admissions@indiraicem.ac.in par."
        ),
    },

    # ── FEES ────────────────────────────────────────────────────────────────────
    {
        "intent": "fees",
        "language": "en",
        "question": "What is the fee structure at ICEM?",
        "answer": (
            "At Indira College of Engineering and Management, ICEM Pune, fees vary by program. "
            "The exact 2026-27 fee structure is available on the website under the FRA approved fee structure. "
            "General ranges: B.Tech engineering programs are approximately 1.2 to 1.5 lakh rupees per year. "
            "MBA is approximately 1.5 lakh per year. MCA is approximately 1.2 lakh per year. "
            "Scholarships are available through MahaDBT for eligible students. "
            "For the most accurate and updated fees, please visit indiraicem.ac.in and check the FRA Fee Structure link, "
            "or call our admissions office at 7720010705 or give a missed call to 1800 267 1999. "
            "You can also email admissions@indiraicem.ac.in."
        ),
    },
    {
        "intent": "fees",
        "language": "hi",
        "question": "ICEM ki fees kitni hai?",
        "answer": (
            "ICEM Pune mein fees program ke hisaab se alag hoti hai. "
            "B.Tech ke liye lagbhag 1.2 se 1.5 lakh rupaye per saal hai. "
            "MBA ke liye lagbhag 1.5 lakh per saal. MCA ke liye 1.2 lakh per saal. "
            "MahaDBT scholarship bhi available hai eligible students ke liye. "
            "Exact fees ke liye 7720010705 par call karein ya 1800 267 1999 par missed call dein."
        ),
    },

    # ── COURSES ─────────────────────────────────────────────────────────────────
    {
        "intent": "courses",
        "language": "en",
        "question": "What programs does ICEM offer?",
        "answer": (
            "Indira College of Engineering and Management, ICEM Pune, offers a wide range of programs. "
            "Undergraduate B.Tech programs: Computer Engineering with specialization in Advanced Computing and Emerging Technologies, "
            "Mechanical Engineering with specialization in Electric Vehicle Technologies, "
            "Artificial Intelligence and Data Science, Electronics and Telecommunication, "
            "Information Technology, and Civil Engineering - all are 4-year programs. "
            "Postgraduate programs: MBA - 2-year Master of Business Administration, "
            "MCA - 2-year Master of Computer Applications, "
            "M.Tech in Mechanical Engineering, and M.Tech in Computer Science. "
            "Integrated programs: BCA plus MCA and BBA plus MBA are also offered. "
            "All programs are affiliated to Savitribai Phule Pune University, SPPU, and approved by AICTE. "
            "ICEM is NAAC accredited."
        ),
    },
    {
        "intent": "courses",
        "language": "hi",
        "question": "ICEM mein kaunse courses hain?",
        "answer": (
            "ICEM Pune mein bahut saare courses available hain. "
            "B.Tech 4 saal ke courses: Computer Engineering, Mechanical Engineering, "
            "Artificial Intelligence and Data Science, Electronics and Telecommunication, IT, aur Civil Engineering. "
            "Postgraduate: MBA 2 saal, MCA 2 saal, M.Tech Mechanical, M.Tech Computer Science. "
            "Integrated courses: BCA plus MCA aur BBA plus MBA bhi available hain. "
            "Sab courses SPPU affiliated aur AICTE approved hain. ICEM NAAC accredited hai."
        ),
    },

    # ── LOCATION ────────────────────────────────────────────────────────────────
    {
        "intent": "location",
        "language": "en",
        "question": "Where is ICEM located?",
        "answer": (
            "Indira College of Engineering and Management, ICEM, is located at "
            "Survey Number 276, At Post Parandwadi, Near Somatne Phata, Tal Maval, "
            "Indira College Road, Parandvadi, Pune, Maharashtra, PIN code 410506. "
            "The campus is also known as Indira Chanakya Campus or ICC. "
            "It is situated near Somatne Phata, which is easily accessible from Pune city. "
            "For directions, you can search for Indira College of Engineering and Management on Google Maps. "
            "You can reach us at 02114 661500 or visit indiraicem.ac.in."
        ),
    },
    {
        "intent": "location",
        "language": "hi",
        "question": "ICEM kahan hai?",
        "answer": (
            "ICEM Pune Parandwadi mein hai, jo Somatne Phata ke paas Tal Maval mein hai. "
            "Pata hai: Survey Number 276, Indira College Road, Parandvadi, Pune, Maharashtra 410506. "
            "Google Maps pe Indira College of Engineering and Management search karo. "
            "Phone: 02114 661500."
        ),
    },

    # ── CONTACT ─────────────────────────────────────────────────────────────────
    {
        "intent": "contact",
        "language": "en",
        "question": "How to contact ICEM?",
        "answer": (
            "You can contact Indira College of Engineering and Management, ICEM, through multiple channels. "
            "Main office phone: 02114 661500. "
            "Admissions helpline: Give a missed call to 1800 267 1999 and our team will call you back. "
            "First Year Engineering admissions: Prof. Ashwin Dharme at 7720010705 or 7720010706, "
            "email: ashwin.dharme@indiraicem.ac.in. "
            "General email: info@indiraicem.ac.in. "
            "Admissions email: admissions@indiraicem.ac.in. "
            "MCA enquiries: Darshana Desai at 8637701203, email: hodmca@indiraicem.ac.in. "
            "MBA enquiries: Archana Salve at 8637701202, email: hodmba@indiraicem.ac.in. "
            "MTech enquiries: Prof. Hemant Darokar at 9822515285, email: hemant.darokar@indiraicem.ac.in. "
            "Social media: Instagram @icem_pune, Facebook ICEM.AVIRAT, LinkedIn - Indira College of Engineering and Management Pune."
        ),
    },
    {
        "intent": "contact",
        "language": "hi",
        "question": "ICEM se kaise contact karein?",
        "answer": (
            "ICEM Pune se contact karne ke kai tarike hain. "
            "Main office: 02114 661500. "
            "Admission helpline: 1800 267 1999 par missed call dein, team call karegi. "
            "Pehle saal admission: 7720010705 ya 7720010706. "
            "Email: admissions@indiraicem.ac.in ya info@indiraicem.ac.in. "
            "Instagram: @icem_pune."
        ),
    },

    # ── TIMINGS ─────────────────────────────────────────────────────────────────
    {
        "intent": "timings",
        "language": "en",
        "question": "What are the college timings?",
        "answer": (
            "Indira College of Engineering and Management, ICEM Pune, generally follows these timings. "
            "The college office and admissions office is open from 9 AM to 5 PM, Monday to Saturday. "
            "The campus is typically closed on Sundays and public holidays. "
            "Academic classes run from approximately 8 AM to 5 PM on weekdays. "
            "For specific department timings or appointment scheduling, please call 02114 661500 "
            "or email info@indiraicem.ac.in."
        ),
    },
    {
        "intent": "timings",
        "language": "hi",
        "question": "College ka time kya hai?",
        "answer": (
            "ICEM Pune ka office Monday se Saturday, subah 9 baje se shaam 5 baje tak khula rehta hai. "
            "Classes subah 8 baje se shaam 5 baje tak hoti hain. "
            "Sunday aur public holidays mein college band rehta hai. "
            "Jyada jaankari ke liye 02114 661500 par call karein."
        ),
    },

    # ── PLACEMENTS ──────────────────────────────────────────────────────────────
    {
        "intent": "placements",
        "language": "en",
        "question": "What is the placement record at ICEM?",
        "answer": (
            "Indira College of Engineering and Management, ICEM Pune, has an excellent placement record. "
            "More than 350 companies recruit from our campus every year. "
            "We have strong corporate partnerships and recruitment drives with top national and multinational companies. "
            "Our placement services include Alumni Mentorship and Placement Guidance, "
            "Corporate Partnerships and Recruitment Drives, Internship and Industry Exposure programs, "
            "and Career Development Workshops covering communication, leadership, mock interviews, and personal branding. "
            "Notable alumni work at companies like Microsoft, Vanderlande in Saudi Arabia, and ABN Amro Bank in Netherlands. "
            "For detailed placement statistics including highest and average packages, "
            "please visit indiraicem.ac.in slash placement or call 7720010705."
        ),
    },
    {
        "intent": "placements",
        "language": "hi",
        "question": "ICEM mein placement kaisa hai?",
        "answer": (
            "ICEM Pune mein 350 se zyada companies campus placement ke liye aati hain. "
            "Alumni Microsoft, ABN Amro Bank, Vanderlande jaise top companies mein kaam karte hain. "
            "College resume building, mock interviews, aur career workshops provide karta hai. "
            "Placement details ke liye indiraicem.ac.in visit karein ya 7720010705 par call karein."
        ),
    },

    # ── FACILITIES ──────────────────────────────────────────────────────────────
    {
        "intent": "facilities",
        "language": "en",
        "question": "What facilities does ICEM have?",
        "answer": (
            "Indira College of Engineering and Management, ICEM Pune, offers world-class facilities. "
            "Labs include: Programming Labs 1 and 2, AI and Research Labs 1 and 2, Project Lab, "
            "Database Management System Lab, iOS Apple Lab, Robotics and Automation Lab, "
            "Mechatronics Lab, CAD and Modelling Lab, Electronics and Digital Labs, "
            "and Communication and IoT Labs. "
            "The campus also has a well-stocked library, sports facilities, canteen, Wi-Fi connectivity, "
            "and medical facilities. "
            "ICEM has a 360-degree virtual campus tour available on the website at indiraicem.ac.in. "
            "Students also have access to ERP systems - ERP Student portal at myindira.edupluscampus.com."
        ),
    },
    {
        "intent": "facilities",
        "language": "hi",
        "question": "ICEM mein kya kya suvidhaen hain?",
        "answer": (
            "ICEM Pune mein world-class facilities hain. "
            "Labs: Programming Labs, AI Research Labs, iOS Apple Lab, Robotics Lab, Mechatronics Lab, "
            "CAD Modelling Lab, Electronics Labs, IoT Labs aur project lab. "
            "Campus mein library, sports facilities, canteen, Wi-Fi, aur medical facility bhi hai. "
            "Virtual campus tour ke liye indiraicem.ac.in visit karein."
        ),
    },

    # ── HOSTEL ──────────────────────────────────────────────────────────────────
    {
        "intent": "hostel",
        "language": "en",
        "question": "Is there hostel facility at ICEM?",
        "answer": (
            "For the most up-to-date information about hostel and accommodation facilities at "
            "Indira College of Engineering and Management, ICEM Pune, "
            "please contact the college directly. "
            "You can call the main office at 02114 661500 "
            "or give a missed call to our admissions helpline 1800 267 1999 and our team will call you back. "
            "You can also email info@indiraicem.ac.in for hostel availability, fees, and facilities."
        ),
    },
    {
        "intent": "hostel",
        "language": "hi",
        "question": "ICEM mein hostel hai kya?",
        "answer": (
            "ICEM Pune mein hostel ki jaankari ke liye seedha college se contact karein. "
            "Phone: 02114 661500 ya 1800 267 1999 par missed call dein. "
            "Email: info@indiraicem.ac.in."
        ),
    },

    # ── TRANSPORT ───────────────────────────────────────────────────────────────
    {
        "intent": "transport",
        "language": "en",
        "question": "Is there bus facility at ICEM?",
        "answer": (
            "For details about transport and bus facility at "
            "Indira College of Engineering and Management, ICEM Pune, "
            "please contact the college directly at 02114 661500 "
            "or give a missed call to 1800 267 1999 and our team will assist you. "
            "The campus is located at Parandwadi near Somatne Phata, Tal Maval, Pune 410506, "
            "which is accessible from major areas of Pune."
        ),
    },

    # ── SCHOLARSHIP ─────────────────────────────────────────────────────────────
    {
        "intent": "scholarship",
        "language": "en",
        "question": "Are there scholarships at ICEM?",
        "answer": (
            "Yes, scholarships are available at Indira College of Engineering and Management, ICEM Pune! "
            "Government scholarships through MahaDBT are available for eligible students. "
            "These include scholarships for SC, ST, OBC, VJNT, and EBC category students. "
            "Merit-based scholarships may also be available. "
            "For complete scholarship information and how to apply, "
            "please visit the MahaDBT portal at mahadbt.maharashtra.gov.in "
            "or contact the college at 02114 661500 or email admissions@indiraicem.ac.in. "
            "You can also give a missed call to 1800 267 1999."
        ),
    },
    {
        "intent": "scholarship",
        "language": "hi",
        "question": "ICEM mein scholarship milti hai kya?",
        "answer": (
            "Haan! ICEM Pune mein MahaDBT government scholarship available hai. "
            "SC, ST, OBC, aur EBC category ke students ke liye special scholarships hain. "
            "Jyada jaankari ke liye 02114 661500 par call karein ya 1800 267 1999 par missed call dein. "
            "Email: admissions@indiraicem.ac.in."
        ),
    },

    # ── RESULTS / EXAMINATION ───────────────────────────────────────────────────
    {
        "intent": "results",
        "language": "en",
        "question": "How to check exam results at ICEM?",
        "answer": (
            "Exam results at Indira College of Engineering and Management, ICEM Pune, "
            "are declared by Savitribai Phule Pune University, SPPU. "
            "You can check your results on the SPPU official website. "
            "The college also has an ERP Student portal at myindira.edupluscampus.com "
            "where you can access your academic records, attendance, and results. "
            "For examination related queries, visit the Examination section on our website indiraicem.ac.in "
            "or contact the examination department at 02114 661500."
        ),
    },
    {
        "intent": "results",
        "language": "hi",
        "question": "ICEM ke result kaise dekhein?",
        "answer": (
            "ICEM ke results SPPU ki official website par available hote hain. "
            "College ka ERP Student portal myindira.edupluscampus.com par bhi results check kar sakte hain. "
            "Phone: 02114 661500."
        ),
    },
]


async def seed():
    print("🌱 Seeding ICEM Knowledge Base...")

    async with AsyncSessionLocal() as db:
        # Delete old FAQs
        await db.execute(delete(FAQ))
        await db.commit()
        print("  ✓ Cleared old FAQ entries")

        # Insert new FAQs
        count = 0
        for data in ICEM_FAQS:
            faq = FAQ(
                intent=data["intent"],
                language=data["language"],
                question=data["question"],
                answer=data["answer"],
                is_active=True,
            )
            db.add(faq)
            count += 1

        await db.commit()
        print(f"  ✓ Inserted {count} comprehensive ICEM FAQ entries")
        print()
        print("Intents covered:")
        intents = {}
        for d in ICEM_FAQS:
            intents[d['intent']] = intents.get(d['intent'], 0) + 1
        for intent, cnt in sorted(intents.items()):
            print(f"  • {intent}: {cnt} language(s)")

    print()
    print("✅ ICEM Knowledge Base ready! COLLEXA now knows about:")
    print("   • 12 Programs (B.Tech, MBA, MCA, M.Tech, Integrated)")
    print("   • Admission process & contact numbers")
    print("   • Fee structure info")
    print("   • 350+ placement companies")
    print("   • All lab facilities")
    print("   • Scholarships (MahaDBT)")
    print("   • Location & transport")
    print("   • Hindi language support")


if __name__ == "__main__":
    asyncio.run(seed())

import asyncio, sys, logging
logging.disable(logging.WARNING)
sys.path.insert(0, '.')
from app.services.nlu import nlu_service

TESTS = [
    ('fees',        'What is the fee structure at ICEM?'),
    ('courses',     'What courses does ICEM offer?'),
    ('admission',   'How to get admission at ICEM?'),
    ('placements',  'Tell me about placements'),
    ('contact',     'What is the contact number?'),
    ('location',    'Where is ICEM located?'),
    ('facilities',  'What labs are available?'),
    ('scholarship', 'Is scholarship available?'),
    ('hostel',      'Do you have hostel facility?'),
    ('timings',     'What are the college hours?'),
]

async def run():
    passed = 0
    print("=" * 55)
    print("  COLLEXA NLU Knowledge Test")
    print("=" * 55)
    for expected_intent, q in TESTS:
        r = await nlu_service.predict_intent(q)
        got = r['intent']
        conf = r['confidence']
        ans = r.get('answer', '')[:70].replace('\n', ' ')
        ok = (got == expected_intent) and conf >= 0.5
        if ok:
            passed += 1
        status = "PASS" if ok else "FAIL"
        print(f"[{status}] {q[:42]}")
        print(f"       intent={got} conf={conf:.2f}")
        if ans:
            print(f"       answer={ans!r}...")
        print()
    print("=" * 55)
    print(f"  Result: {passed}/{len(TESTS)} tests passed")
    print("=" * 55)

asyncio.run(run())

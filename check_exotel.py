import httpx

API_KEY = "ece70b3a00b7a40d2afbf4bdf80420e0cb056792ac929140"
API_TOKEN = "6dde1d7a3da208c12bac0535286328324b34c9c64e3e6dd3"
SID = "indiracollege1"
PHONE_SID = "51b47a21c0f9d4765ddf60eddd13ce9e"

TUNNEL_URL = "https://environments-traffic-liz-nurse.trycloudflare.com"

# Update the phone number to use our webhook URL directly
# This bypasses the Exotel flow/app and lets Exotel execute our ExoML
r = httpx.post(
    f"https://api.exotel.com/v1/Accounts/{SID}/IncomingPhoneNumbers/{PHONE_SID}.json",
    auth=(API_KEY, API_TOKEN),
    data={
        "VoiceUrl": f"{TUNNEL_URL}/voice/incoming",
        "VoiceMethod": "POST",
        "StatusCallback": f"{TUNNEL_URL}/voice/status",
        "StatusCallbackMethod": "POST",
    }
)

print(f"Status: {r.status_code}")
print(f"Response: {r.text[:1000]}")

if r.status_code == 200:
    import json
    data = r.json()
    num = data.get("IncomingPhoneNumber", data)
    print(f"\n=== UPDATED CONFIG ===")
    print(f"  VoiceUrl: {num.get('VoiceUrl')}")
    print(f"  VoiceMethod: {num.get('VoiceMethod')}")
    print(f"  StatusCallback: {num.get('StatusCallback')}")
    print(f"  StatusCallbackMethod: {num.get('StatusCallbackMethod')}")
    print(f"\nSUCCESS! Phone number now points directly to your webhook.")
else:
    print(f"\nFAILED. Check API credentials or try again.")

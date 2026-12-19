
import sys
import platform
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError, TZPATH

print("Python version:", sys.version)
print("Platform:", platform.platform())
print("Timezone search paths:", TZPATH)

try:
    tz = ZoneInfo("Asia/Kolkata")
    print("\nSUCCESS: Asia/Kolkata is available.")
    print("Timezone:", tz)
    print("UTC offset:", __import__("datetime").datetime(
        2026, 10, 30, 9, 42, tzinfo=__import__("datetime").timezone.utc
    ).astimezone(tz).utcoffset())

except ZoneInfoNotFoundError as exc:
    print("\nFAILED: Timezone database entry not found.")
    print("Error:", repr(exc))

    try:
        import tzdata
        print("tzdata package version:", tzdata.__version__)
    except ImportError:
        print("tzdata package is NOT installed.")

except Exception as exc:
    print("\nUNEXPECTED ERROR:", type(exc).__name__, str(exc))

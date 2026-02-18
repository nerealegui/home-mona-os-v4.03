# test_github_api.py
import urllib.request
import json

GITHUB_USERNAME = "nerealegui"  # change this to your username

DETAILS_URL = f"https://api.github.com/users/{GITHUB_USERNAME}"
CONTRIB_URL = f"https://github.com/{GITHUB_USERNAME}.contribs"
AVATAR_URL = f"https://wsrv.nl/?url=https://github.com/{GITHUB_USERNAME}.png&w=75&output=png"


def test_user_data():
    print(f"=== Testing User Data API: {DETAILS_URL} ===")
    req = urllib.request.Request(DETAILS_URL, headers={"User-Agent": "GitHub Universe Badge 2025"})
    response = urllib.request.urlopen(req)
    data = json.loads(response.read())

    print(f"Status: {response.status}")
    print(f"Keys in response: {list(data.keys())}")
    print()

    # Check the specific keys the badge uses
    for key in ["login", "name", "followers", "public_repos"]:
        value = data.get(key, "<<MISSING>>")
        print(f"  {key}: {value!r}")

    # Validate what the badge code expects
    if "login" not in data:
        print("\n  ERROR: 'login' key missing — badge would fail!")
        if "message" in data:
            print(f"  API message: {data['message']}")
    if data.get("name") is None:
        print("\n  WARNING: 'name' is null — badge .get() fallback will be used")

    print()


def test_contrib_data():
    print(f"=== Testing Contrib Data: {CONTRIB_URL} ===")
    req = urllib.request.Request(CONTRIB_URL, headers={"User-Agent": "GitHub Universe Badge 2025"})
    response = urllib.request.urlopen(req)
    data = json.loads(response.read())

    print(f"Status: {response.status}")
    print(f"Keys in response: {list(data.keys())}")

    for key in ["total_contributions", "weeks"]:
        if key in data:
            if key == "weeks":
                print(f"  {key}: {len(data[key])} weeks")
            else:
                print(f"  {key}: {data[key]!r}")
        else:
            print(f"  ERROR: '{key}' key missing — badge would fail!")

    print()


def test_avatar():
    print(f"=== Testing Avatar URL: {AVATAR_URL} ===")
    req = urllib.request.Request(AVATAR_URL, headers={"User-Agent": "GitHub Universe Badge 2025"})
    response = urllib.request.urlopen(req)
    data = response.read()
    print(f"Status: {response.status}")
    print(f"Content length: {len(data)} bytes")
    # Check it looks like a PNG
    if data[:4] == b'\x89PNG':
        print("  Valid PNG file")
    else:
        print(f"  WARNING: Does not look like PNG. First bytes: {data[:20]}")
    print()


if __name__ == "__main__":
    test_user_data()
    test_contrib_data()
    test_avatar()
    print("All tests complete.")
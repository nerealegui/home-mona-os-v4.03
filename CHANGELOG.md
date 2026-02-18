# Changelog — `badge/apps/badge/__init__.py`

Changes made to the badge app's data-fetching and caching logic relative to the original [`badger/home` @ `mona-os-v4.03`](https://github.com/badger/home/releases/tag/mona-os-v4.03).

Original file: [`badge/apps/badge/__init__.py`](https://github.com/badger/home/blob/mona-os-v4.03/badge/apps/badge/__init__.py)

---

## Summary of Changes

### 1. Error Handling in Data Fetch Tasks

**Problem:** The original `try/except` block in `User.draw()` only caught `StopIteration`. Any other exception (network error, JSON parse failure, API rate limiting) would crash the badge silently — no error was shown on screen.

**Fix:** Added a general `except Exception` handler that captures the error, resets the task, and stores the message in `self._error` for on-screen display (truncated to 40 characters to fit the badge screen).

```python
# Before
try:
    next(self._task)
except StopIteration:
    self._task = None

# After
try:
    next(self._task)
except StopIteration:
    self._task = None
    self._error = None
except Exception as e:
    self._task = None
    self._error = str(e)[:40]
```

### 2. Persistent Error Display

**Problem:** Even after adding error catching, the error message only showed for a single frame before the code retried and entered an infinite loop.

**Fix:**
- Added `self._error = None` to `User.update()` to track errors across frames.
- Added `and not self._error` to the fetch condition so it stops retrying on failure.
- Error is cleared (`self._error = None`) only on successful task completion (`StopIteration`).
- Error message is displayed persistently via `if self._error: handle = self._error`.

### 3. Resilient JSON Parsing in `get_user_data()`

**Problem:** The original code used direct dictionary access (`r["name"]`, `r["login"]`, etc.). If the GitHub API returned an error response (e.g., rate limit exceeded) or if `name` was `null`, a `KeyError` would crash the badge.

**Fix:**
- Added `if "login" not in r` validation to detect non-user API responses (rate limits, errors).
- Changed `r["name"]` to `r.get("name") or user.handle` — handles both missing keys and `null` values.
- Changed `r["followers"]` and `r["public_repos"]` to `.get()` with `0` defaults.

```python
# Before
user.name = r["name"]
user.handle = r["login"]
user.followers = r["followers"]
user.repos = r["public_repos"]

# After
if "login" not in r:
    raise ValueError(r.get("message", "invalid response"))
user.name = r.get("name") or user.handle
user.handle = r["login"]
user.followers = r.get("followers", 0)
user.repos = r.get("public_repos", 0)
```

### 4. Corrupt Cache File Cleanup

**Problem:** If a fetch saved an invalid response to disk (e.g., an HTML error page saved as `/user_data.json`), the cached file would persist. On subsequent attempts, `async_fetch_to_disk` would see the file exists and skip the download, causing the same parse error forever.

**Fix:** All three fetch functions (`get_user_data`, `get_contrib_data`, `get_avatar`) now wrap their parsing in `try/except`. On failure, the corrupt cached file is deleted with `os.remove()` before raising the error, so the next attempt re-downloads.

### 5. Force Update Rate Limit Protection

**Problem:** `self._force_update` stayed `True` across all three sequential tasks (user data → contribs → avatar), causing every task to re-download even if a previous one just succeeded. This could exhaust the GitHub API rate limit (60 req/hour unauthenticated).

**Fix:** `self._force_update = False` is set after each task is created, so only the first task uses force mode.

### 6. Full Cache Reset on A+C (Force Refresh)

**Problem (original):** Pressing A+C called `user.update(True)` but didn't clear cached files. Old data persisted on disk.

**Fix:** The A+C handler now:
1. Deletes all cached files (`/user_data.json`, `/contrib_data.json`, `/avatar.png`)
2. Removes the `secrets` module from Python's import cache (`del sys.modules["secrets"]`)
3. Clears the `WIFI_SSID` and `WIFI_PASSWORD` globals (declared with `global` in `update()`)
4. Clears `user.handle` so the username is re-read from `secrets.py`

```python
# Before
if io.BUTTON_A in io.held and io.BUTTON_C in io.held:
    connected = False
    user.update(True)

# After
if io.BUTTON_A in io.held and io.BUTTON_C in io.held:
    connected = False
    for f in ("/user_data.json", "/contrib_data.json", "/avatar.png"):
        try:
            os.remove(f)
        except:
            pass
    if "secrets" in sys.modules:
        del sys.modules["secrets"]
    WIFI_SSID = None
    WIFI_PASSWORD = None
    user.handle = None
    user.update(True)
```

### 7. Global Declaration Fix

**Problem:** `WIFI_SSID = None` and `WIFI_PASSWORD = None` inside `update()` created local variables instead of modifying the module-level globals, so the WiFi credentials were never actually cleared.

**Fix:** Changed `global connected, force_update` to `global connected, force_update, WIFI_SSID, WIFI_PASSWORD`.

---

## Flow Diagram

```mermaid
flowchart TD
    A[update called every frame] --> B[Clear screen]
    B --> C{A+C held?}
    C -->|Yes| D[Delete cached files]
    D --> D2[Clear secrets module cache]
    D2 --> D3[Reset WIFI_SSID / WIFI_PASSWORD globals]
    D3 --> D4[Clear user.handle]
    D4 --> D5[user.update force_update=True]
    D5 --> E
    C -->|No| E{get_connection_details?}
    E -->|No secrets| F[Show Missing Details screen]
    E -->|Has secrets| G{wlan_start?}
    G -->|Failed| H[Show Connection Failed screen]
    G -->|Connected| I[user.draw]

    I --> J{Data complete?}
    J -->|Yes| K[Show handle, name, stats, avatar]
    J -->|No| L{Has error?}
    L -->|Yes| M[Show error message]
    L -->|No| N{What's missing?}
    N -->|name| O[Fetch user data]
    N -->|contribs| P[Fetch contrib data]
    N -->|avatar| Q[Fetch avatar]

    O --> R[next task]
    P --> R
    Q --> R

    R --> S{Result?}
    S -->|StopIteration| T[Task done, clear error]
    S -->|Exception| U[Store error, delete corrupt cache]
    S -->|Yielded| V[Continue next frame]

    T --> K
    U --> M
```

---

## Raw Diff

Diff against [`badger/home@mona-os-v4.03`](https://github.com/badger/home/blob/mona-os-v4.03/badge/apps/badge/__init__.py):

```diff
--- a/badge/apps/badge/__init__.py  (badger/home @ mona-os-v4.03)
+++ b/badge/apps/badge/__init__.py  (nerealegui/home-mona-os-v4.03)

@@ get_user_data @@
 def get_user_data(user, force_update=False):
     message(f"Getting user data for {user.handle}...")
     yield from async_fetch_to_disk(DETAILS_URL.format(user=user.handle), "/user_data.json", force_update)
-    r = json.loads(open("/user_data.json", "r").read())
-    user.name = r["name"]
-    user.handle = r["login"]
-    user.followers = r["followers"]
-    user.repos = r["public_repos"]
-    del r
+    try:
+        r = json.loads(open("/user_data.json", "r").read())
+        if "login" not in r:
+            raise ValueError(r.get("message", "invalid response"))
+        user.name = r.get("name") or user.handle
+        user.handle = r["login"]
+        user.followers = r.get("followers", 0)
+        user.repos = r.get("public_repos", 0)
+        del r
+    except Exception as e:
+        try:
+            os.remove("/user_data.json")
+        except:
+            pass
+        raise RuntimeError(f"Bad user data: {e}")
     gc.collect()

@@ get_contrib_data @@
 def get_contrib_data(user, force_update=False):
     message(f"Getting contribution data for {user.handle}...")
     yield from async_fetch_to_disk(CONTRIB_URL.format(user=user.handle), "/contrib_data.json", force_update)
-    r = json.loads(open("/contrib_data.json", "r").read())
-    user.contribs = r["total_contributions"]
-    user.contribution_data = [[0 for _ in range(53)] for _ in range(7)]
-    for w, week in enumerate(r["weeks"]):
-        for day in range(7):
-            try:
-                user.contribution_data[day][w] = week["contribution_days"][day]["level"]
-            except IndexError:
-                pass
-    del r
+    try:
+        r = json.loads(open("/contrib_data.json", "r").read())
+        user.contribs = r["total_contributions"]
+        user.contribution_data = [[0 for _ in range(53)] for _ in range(7)]
+        for w, week in enumerate(r["weeks"]):
+            for day in range(7):
+                try:
+                    user.contribution_data[day][w] = week["contribution_days"][day]["level"]
+                except IndexError:
+                    pass
+        del r
+    except Exception as e:
+        try:
+            os.remove("/contrib_data.json")
+        except:
+            pass
+        raise RuntimeError(f"Bad contrib data: {e}")
     gc.collect()

@@ get_avatar @@
 def get_avatar(user, force_update=False):
     message(f"Getting avatar for {user.handle}...")
     yield from async_fetch_to_disk(USER_AVATAR.format(user=user.handle), "/avatar.png", force_update)
-    user.avatar = Image.load("/avatar.png")
+    try:
+        user.avatar = Image.load("/avatar.png")
+    except Exception as e:
+        try:
+            os.remove("/avatar.png")
+        except:
+            pass
+        raise RuntimeError(f"Bad avatar: {e}")

@@ User.update @@
     def update(self, force_update=False):
         ...
         self._force_update = force_update
+        self._error = None

@@ User.draw — fetch condition @@
-        if (not self.handle or not self.avatar or not self.contribs) and connected:
+        if (not self.handle or not self.avatar or not self.contribs) and connected and not self._error:
             if not self.name:
                 handle = "fetching user data..."
                 if not self._task:
                     self._task = get_user_data(self, self._force_update)
+                    self._force_update = False
             elif not self.contribs:
                 handle = "fetching contribs..."
                 if not self._task:
                     self._task = get_contrib_data(self, self._force_update)
+                    self._force_update = False
             else:
                 handle = "fetching avatar..."
                 if not self._task:
                     self._task = get_avatar(self, self._force_update)
+                    self._force_update = False

@@ User.draw — exception handling @@
             try:
                 next(self._task)
             except StopIteration:
                 self._task = None
+                self._error = None
+            except Exception as e:
+                self._task = None
+                self._error = str(e)[:40]
+
+        if self._error:
+            handle = self._error

@@ update — global declaration @@
-    global connected, force_update
+    global connected, force_update, WIFI_SSID, WIFI_PASSWORD

@@ update — A+C reset handler @@
     if io.BUTTON_A in io.held and io.BUTTON_C in io.held:
         connected = False
+        for f in ("/user_data.json", "/contrib_data.json", "/avatar.png"):
+            try:
+                os.remove(f)
+            except:
+                pass
+        # Clear cached secrets so new username is picked up
+        if "secrets" in sys.modules:
+            del sys.modules["secrets"]
+        WIFI_SSID = None
+        WIFI_PASSWORD = None
+        user.handle = None
         user.update(True)
```

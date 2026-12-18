# Phone setup (Android, MacroDroid)

STATUS: WORKING 2026-12-18. A real notification reached the dashboard through the
generated forward macro (T-009). Steps follow the T-006 research and the real server.py
startup output. Cleartext HTTP confirmed 2026-12-18: MacroDroid's HTTP Request action POSTed plain
`http://` to the Mac's LAN address and got 200 (T-009, first check).

This sends every Android notification to the bedside Mac over home WiFi. Nothing goes through
a cloud service: MacroDroid posts directly to the Mac's LAN address. Background:
[[02-architecture]], [[ADR-003-lan-exposure-model]].

---

## What you need

- The phone and the Mac on the same home WiFi.
- MacroDroid from the Play Store. The free tier is enough, since this uses 2 of its 5 macros.
- The server started in LAN mode (`./run.sh` or `python3 server.py`, not `--bind 127.0.0.1`).
  If it listens on 127.0.0.1 only, the phone's request times out.
- Two values from the Mac, printed by `server.py` when it starts:
  - the line `phone ingest URL:       http://<mac-lan-ip>:8099/api/notify`
  - the token, on the line `new ingest token (saved to ...)`. It is printed only the first
    time it is created. To see it again later, start the server with
    `python3 server.py --show-token`, or run `cat ~/.config/bedside-dash/token`.

Give the Mac a fixed address in the router (a DHCP reservation). If its LAN IP changes, the
phone posts to nowhere and the feed just goes quiet.

## Fast path: import generated macros (T-026)

Instead of building sections 2 and 2b by hand, the macros can be generated as files and
imported. This is what was used on 2026-12-18.

1. Build one throwaway macro by hand (Empty Trigger plus the HTTP Request with URL and token,
   as in the T-009 first check) and export it with Share. Its HttpRequestAction is the
   template, so the generated files match this MacroDroid version.
2. On the Mac, a generator kept outside the repo (`~/.config/bedside-dash/macros/`, because
   its output holds the token, the Mac's address and the WiFi name) writes
   `Bedside_forward.macro` and `Bedside_heartbeat.macro`.
3. Serve them briefly on the LAN, download them on the phone, and open each with
   MacroDroid. Import opens the macro in the editor as an unsaved draft: save it, or it
   does not appear in the Macros list.

What the generated macros contain:
- **Bedside forward**: Notification Received (all applications, ignore ongoing), WiFi
  Connected constraint for the home network, HTTP Request POST with Content-Type
  `text/plain` and a three-line body `{not_app_name}`, `{not_title}`, `{notification}`.
  The server reads line 1 as app, line 2 as title and the rest as body (see
  [[02-architecture]], plain-text form). This avoids the dictionary steps in section 2.
- **Bedside heartbeat**: Regular Interval every 15 minutes plus WiFi connected to the home
  network, the same constraint, and the JSON ping body.

Afterwards delete the exported test macro from the Mac's Downloads and the downloaded
`.macro` files on the phone; they contain the token.

## 1. Let the Mac accept the connection

Start the server on the Mac: `./run.sh`, or `python3 server.py`. The first time, macOS asks
whether python3 may accept incoming network connections. Click **Allow**. If you missed the
prompt, go to System Settings > Network > Firewall > Options and set python3 to "Allow
incoming connections".

## 2. Build the macro

In MacroDroid, tap Add Macro.

**Trigger: Notification > Notification Received**
- Application: Any Application. Exclude MacroDroid itself, or its own notifications will loop.
- Text: Any.
- Tick "Ignore ongoing/persistent notifications".
- Leave "Prevent multiple triggers" on.

**Constraint: WiFi State > Connected to Network**, and pick your home network. This keeps the
phone from trying to reach a home-only address over mobile data.

**Actions, in this order:**
1. Variables > Set Variable. Create a new local variable `n` of type Dictionary. Set key
   `app` to `{not_app_name}`.
2. Set Variable `n`, key `title`, value `{not_title}`.
3. Set Variable `n`, key `body`, value `{notification}`.
4. Connectivity > HTTP Request:
   - Method: POST
   - URL: the ingest URL from the Mac
   - Header Params: add `X-Bedside-Token` with the token as the value
   - Content Body: content type `application/json`, body text `{lvjson=n}`
   - Optional: save the response code to an integer variable, so failures show in the
     System Log.

Name the macro "Bedside forward" and save it.

Why the dictionary: `{lvjson=n}` makes MacroDroid write valid JSON, so quotes and line breaks
in a message are escaped. If you typed magic text straight into a hand-written JSON body, a
message containing `"` would break it and the server would reply 400.

If dictionaries are awkward in your MacroDroid version, add a JSON Output action (`n` into a
string variable `nJson`) and use `{lv=nJson}` as the body. It produces the same result.

## 2b. Heartbeat macro (powers "phone last seen")

The dashboard shows when it last heard from the phone. Notifications alone are too irregular
for that, since a quiet night would look like a fault. So a second macro sends a small ping.
Pings never appear as notifications.

Add a second macro:
- **Triggers:**
  - Date/Time > Regular Interval, every 15 minutes.
  - Connectivity > WiFi State Change > Connected to Network, choosing your home network. This
    pings as soon as you get home.
- **Constraint:** WiFi State > Connected to Network (home network).
- **Action:** HTTP Request, POST, the same URL and `X-Bedside-Token` header as above. Content
  type is `application/json` and the body is literally `{"ping": true}`.

Name it "Bedside heartbeat". This uses 2 of the 5 free macros.

On the dashboard, the feed header shows "phone · 4m ago". After about 45 minutes without
contact it gets slightly brighter. Typical causes: you're out, the phone is off WiFi, battery
saving stopped MacroDroid, or the Mac's address changed (see the DHCP reservation note below).

## 3. Grant access and stop Android killing it

- Give MacroDroid **Notification access** when it asks (Settings > Notifications > Device &
  app notifications).
- Exempt MacroDroid from **battery optimisation**. On Samsung, also add it to "Never sleeping
  apps" (Settings > Battery > Background usage limits). Without this, Android quietly stops
  forwarding after a while.
- After any Android update, check that notification access is still granted.
- Allow **Alarms & reminders** (exact alarms) for MacroDroid (Settings > Apps > MacroDroid).
  Without it the System Log says "Could not schedule exact alarm as permission not granted",
  and the 15-minute heartbeat fires late, so "phone last seen" can drift toward the 45-minute
  mark on a quiet night.
- Set MacroDroid's **Location** permission to **Allow all the time** and turn on **Use precise
  location** (Settings > Apps > MacroDroid > Permissions > Location). Keep the phone's
  Location toggle on. Android only shows the WiFi name to a background app with this
  permission; without it the name reads as unknown, so the home-network constraint fails and
  both macros stop sending. The System Log then says "did not fire because constraint failed:
  Wifi Connected" while the phone is on the home WiFi. The "Connected to network" trigger can
  still fire once on its own, which makes it look as if everything works. Do not remove the constraint to get
  around it: it keeps the token and notification text off other networks.
- Turn off **Pause app activity if unused** (or "Remove permissions if unused") on the same
  app page, so Android does not take these permissions back later.
- To check: tap the WiFi constraint in the macro and use **Test constraint**; it should say
  true while you are home.

## 4. Test it

1. On the phone, long-press the macro and choose **Test actions**. Then open MacroDroid's
   System Log.
   - A 200 response means it worked, and a test item should appear on the dashboard within
     about 2 seconds.
   - 401 means the token is wrong or the header name is misspelled.
   - 400 means the body is not valid JSON. Check that the body is `{lvjson=n}`.
   - "CLEARTEXT communication not permitted" would mean MacroDroid refused plain HTTP. It did
     not on the first real test (2026-12-18), but report it if a later version starts to.
   - A timeout means the firewall blocked it, the IP is wrong, or the phone is on a
     different network.
2. Send yourself a real message, ideally one with a `"` in it and a line break, and confirm it
   shows correctly.

## Leaving home and coming back

- When the phone leaves the home WiFi, the "Connected to Network" constraint stops the macro
  from firing. Nothing is sent over mobile data, and nothing is queued. Notifications that
  arrive while you're out stay on the phone only.
- When the phone rejoins the home WiFi, forwarding resumes by itself. Only new notifications
  appear on the screen; the ones from while you were away are not replayed.
- The Mac must keep the same LAN address, because the macro posts to a fixed IP. If the
  laptop leaves and rejoins, or the router restarts, the address may change. The phone then
  posts to the old address and the feed goes quiet with no error. Prevent this with a DHCP
  reservation for the Mac in the router. `server.py` prints the current ingest URL at
  startup, so you can compare it with the macro's URL.
- Closing the laptop lid sleeps the Mac even while caffeinate is running, so the server
  pauses. It resumes when the lid opens, and the bulb is found again automatically.

## What to expect

- Android 15 and newer hide one-time codes from apps like MacroDroid. OTP notifications show
  up with their text replaced by a "sensitive content hidden" style message.
- Android 16 groups notifications and posts empty group summaries. The server drops items
  whose title and body are both empty, so these never reach the screen.
- `{notification}` is the main text only. Some messaging apps put long content in
  `{not_text_big}`. If bodies look cut short for an app, swap that variable in action 3.
- The free tier of MacroDroid shows ads and contains analytics libraries. Notification text
  only goes to the URL you configured, but the app's own telemetry leaves the network. Pro, a
  one-time purchase, removes the ads.

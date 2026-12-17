# Phone setup (Android, MacroDroid)

STATUS: DRAFT 2026-12-17. Steps follow the T-006 research and the real server.py startup
output. The cleartext-HTTP check still needs confirming on the first real phone test (T-009).

This sends every Android notification to the bedside Mac over home WiFi. Nothing goes through
a cloud service: MacroDroid posts directly to the Mac's LAN address. Background:
[[02-architecture]], [[ADR-003-lan-exposure-model]].

---

## What you need

- The phone and the Mac on the same home WiFi.
- MacroDroid from the Play Store. The free tier is enough, since this uses 1 of its 5 macros.
- Two values from the Mac, printed by `server.py` when it starts:
  - the line `phone ingest URL:       http://<mac-lan-ip>:8099/api/notify`
  - the token, on the line `new ingest token (saved to ...)`. It is printed only the first
    time it is created. To see it again later, start the server with
    `python3 server.py --show-token`, or run `cat ~/.config/bedside-dash/token`.

Give the Mac a fixed address in the router (a DHCP reservation). If its LAN IP changes, the
phone posts to nowhere and the feed just goes quiet.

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

## 3. Grant access and stop Android killing it

- Give MacroDroid **Notification access** when it asks (Settings > Notifications > Device &
  app notifications).
- Exempt MacroDroid from **battery optimisation**. On Samsung, also add it to "Never sleeping
  apps" (Settings > Battery > Background usage limits). Without this, Android quietly stops
  forwarding after a while.
- After any Android update, check that notification access is still granted.

## 4. Test it

1. On the phone, long-press the macro and choose **Test actions**. Then open MacroDroid's
   System Log.
   - A 200 response means it worked, and a test item should appear on the dashboard within
     about 2 seconds.
   - 401 means the token is wrong or the header name is misspelled.
   - 400 means the body is not valid JSON. Check that the body is `{lvjson=n}`.
   - "CLEARTEXT communication not permitted" means MacroDroid refused plain HTTP. Stop here
     and report it, because the design assumes plain HTTP on the LAN.
   - A timeout means the firewall blocked it, the IP is wrong, or the phone is on a
     different network.
2. Send yourself a real message, ideally one with a `"` in it and a line break, and confirm it
   shows correctly.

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

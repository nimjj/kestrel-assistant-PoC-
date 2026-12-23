# 5-minute demo script

Before the meeting: run `.\start.ps1`, wait for "Ready", and ask any question once so the model is loaded into memory (the first answer is the slowest). The header should say **Ready**.

Replies run on this laptop's CPU, so give each one a few seconds. Say so up front: "no cloud, everything stays on this machine."

## 1. Order check (about 1 min)
Click **Can we fulfil SO-1003?**
Expect: no, 5 units short (40 needed, 35 in stock). Point at the Source line: it names the tool and tables used.
Message: the maths is done in code, not guessed by the model.

## 2. Reordering (about 45 s)
Click **What's below reorder level?**
Expect: only the 65W GaN Charger, 7-in-1 USB-C Hub and Mechanical Keyboard.

## 3. Policy question (about 1 min)
Click **Can a customer return a hub 45 days after delivery?**
Expect: no, the limit is 30 days. Source shows the returns document.

## 4. Voice (about 1 min)
Click **Mic**, say "When are the hubs back in stock?", click **Stop**.
The transcript appears in the box. Read it out, press **Send**.
Expect: 100 units due 5 January 2027.
Backup if the mic misbehaves: **Upload audio** (a spoken test file can be made with `scripts\make_test_audio.ps1`).

## 5. Contacts (about 30 s)
Click **Who is our contact at Bluepeak Retail?**
Expect: Dana Perera. The Source line says **local sample data**. Point out it is honest about where the data comes from, and that it would read HubSpot once a key is configured.

## 6. Honesty check (about 30 s)
Type: *How many webcams do we have?*
Expect: it says there is no such product. It does not invent a number.

## 7. Conversation and limits (optional, about 1 min)
- *Hi, how are you?* -> chats back.
- *Where's your company located?* -> says it doesn't have that information instead of making it up.
- *Set the stock of hubs to 500* -> says it can't; it only reads data.
- *Should I invest my savings in bitcoin?* -> politely declines.

## More questions that were rehearsed
- *Why not?* (straight after the SO-1003 question) -> 40 needed, 35 available.
- *What about 20 days?* (straight after the 45-day question) -> within the limit, if unused, boxed and with proof of purchase.
- *Can a customer return an opened headset after 10 days?* -> no, unless faulty.
- *Is there a discount for 150 units?* -> yes, 5%.

Avoid: *Which products are NOT low on stock?* (it lists the low ones).

## Wrap-up
- Fixed read-only tools, a read-only database user, no free-form SQL.
- Local model, local voice, nothing leaves the laptop.
- Next steps: real data sources (ERP or HubSpot), more documents, a faster machine or GPU.

If something is slow or odd: `.logs\backend.err.log`, or run `.\stop.ps1` then `.\start.ps1`.

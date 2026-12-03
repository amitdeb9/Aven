"""Skills that ship with Aven, in SKILL.md form.

They live in a Python module (not loose .md files) so they travel inside both the full app and the
small code updates without changing how the app is packaged. Your own skills are ordinary folders:
workspace/skills/<name>/SKILL.md, and one with the same name replaces the bundled skill.
"""

from typing import Dict

BUNDLED: Dict[str, str] = {}

BUNDLED["daily-briefing"] = """---
name: daily-briefing
description: A spoken briefing for the day - weather, calendar, to-dos, reminders and headlines. Use for "brief me", "start my day", "what does my day look like".
triggers: [brief me on my day, start my day, what does my day look like, plan my day]
---

1. `run_command` "what is the weather" and `run_command` "will it rain today".
2. `run_command` "what is on my calendar today".
3. `run_command` "read my to do list" and `list_tasks` for reminders due today.
4. `run_command` "latest news" and keep only the two most important headlines.
5. Answer in at most five short sentences, in this order: weather, calendar, to-dos, reminders, news.
   Leave out any part that came back empty instead of saying it is empty.
"""

BUNDLED["draft-message"] = """---
name: draft-message
description: Write an email, reply or message for the user and either type it where their cursor is or copy it. Use for "write an email to...", "draft a reply", "reply to this politely".
triggers: [draft an email, draft a reply, write a reply, write an email saying, reply to this email]
---

1. If replying to something, read it first: `browser_page` for webmail, otherwise `clipboard_read`
   (ask the user to copy the message if both are empty).
2. Write the draft: friendly, direct, under 120 words unless asked for more. Use the user's name from ABOUT THE USER
   as the sign-off if you know it. No placeholders like [Name] - leave out what you don't know.
3. `clipboard_write` the draft.
4. If the user said "type it" or "write it here", also `type_text` it.
5. Say "The draft is on your clipboard" plus a one-sentence gist. Never send anything yourself unless asked;
   to send, use `send_message` (it asks the user to confirm).
"""

BUNDLED["end-of-day"] = """---
name: end-of-day
description: Wrap up the working day - what got done, what is left, what is on tomorrow. Use for "wrap up my day", "end of day review", "what did I do today".
triggers: [wrap up my day, end of day review, what did i do today, daily review]
---

1. `memory_search` today's date (YYYY-MM-DD) to recall what the user asked for today.
2. `run_command` "read my to do list".
3. `run_command` "what is on my calendar tomorrow".
4. Say three short sentences: what got done today, what is still open, and the first thing tomorrow.
5. `ask_user` "Anything you want me to remember for tomorrow?" and `remember` the answer if there is one.
"""

BUNDLED["explain-screen"] = """---
name: explain-screen
description: Explain or help with whatever is on screen - an error message, a form, a chart, a piece of code. Use for "help me with this", "what does this error mean", "explain this".
triggers: [what does this error mean, explain this error, help me with this error, explain what is on my screen]
---

1. `look_at_screen` with the user's question. If screen reading is unavailable, use `browser_page` (web pages)
   or `clipboard_read` (ask the user to copy the text first).
2. If it is an error message, `web_search` the exact message text to find the usual cause and fix.
3. Say what it means in one sentence and the most likely fix in one more.
4. If the fix is a command or code, put it on the clipboard with `clipboard_write` and say it is ready to paste.
"""

BUNDLED["focus-session"] = """---
name: focus-session
description: Set up a distraction-free work session for a chosen length and wrap it up afterwards. Use for "help me focus for 45 minutes", "deep work", "study session".
triggers: [help me focus, deep work, study session, focus for]
---

1. Work out the length from the request (default 25 minutes).
2. `run_command` "clean workspace", then `run_command` "set volume to 20".
3. `run_command` "keep my mac awake for <length> minutes".
4. `run_command` "set a timer for <length> minutes".
5. `schedule_task` with task "tell me my focus session is over and read my to do list" and when "in <length> minutes".
6. Say one encouraging sentence with the end time.
"""

BUNDLED["git-helper"] = """---
name: git-helper
description: Everyday git work in a project folder - status, what changed, commit, pull, push, new branch. Use when the user mentions git, commit, push, pull, branch or "my changes".
triggers: [commit my changes, push my changes, git status, what did i change, pull the latest]
---

Work in the folder the user names. If they don't name one, `ask_user` which project, then `find_files` for it.

- "status" / "what changed": `shell` `git status --short` and `git diff --stat`. Summarise in one sentence.
- "commit": `shell` `git diff --stat` first, write a clear one-line message from what changed,
  then `shell` `git add -A && git commit -m "<message>"`. Say the message you used.
- "pull" / "push": run it and report the result in a sentence. If push is rejected, say so and suggest pulling first.
  Never force-push and never run reset --hard unless the user says those exact words.
- "new branch X": `shell` `git checkout -b <kebab-case-name>`.

Pass the project path as `cwd` on every shell call.
"""

BUNDLED["research-topic"] = """---
name: research-topic
description: Research a topic on the web and save a short written summary with sources. Use for "research X", "find out about X and write it up", "compare X and Y".
triggers: [research, write a report on, write up a summary of, compare]
---

1. `web_search` the topic. If the user asked a comparison, search each side separately.
2. Pick the two or three most trustworthy results and `fetch_url` each one.
3. Write a summary of 150-250 words in plain text: a one-line answer first, then the key points,
   then a "Sources" list with the links.
4. `write_file` it to `~/Desktop/<topic>-notes.md`.
5. Say one sentence with the headline finding, and that the notes are on the Desktop.
   Never read the whole summary aloud unless asked.
"""

BUNDLED["system-checkup"] = """---
name: system-checkup
description: Check the Mac's health - battery, storage, memory, processor hogs, internet - and suggest one fix. Use for "why is my mac slow", "check my mac", "is everything okay with my computer".
triggers: [check my mac, check up on my mac, is my mac okay, mac checkup, system checkup]
---

1. `run_command` each of: "battery health", "how much disk space", "memory usage", "what is using my cpu", "is the internet working".
2. Decide what is actually worth mentioning: battery condition not normal, less than 15 percent disk free,
   memory nearly full, or one app using more than 80 percent of the processor.
3. Say the overall verdict in one sentence ("Your Mac is healthy" or the one main problem),
   then one practical suggestion if there is a problem (for example quitting the app that is hogging the processor).
"""

BUNDLED["tidy-downloads"] = """---
name: tidy-downloads
description: Sort the Downloads folder into subfolders by file type. Use for "clean up my downloads", "organize downloads", "tidy my desktop" (same steps with ~/Desktop).
triggers: [clean up my downloads, organize my downloads, tidy my downloads, organise my downloads, sort my downloads]
---

1. `list_dir` the folder (default `~/Downloads`).
2. Tell the user how many loose files there are and `ask_user` "Shall I sort them into folders by type?".
   Stop if they say no.
3. With one `shell` command create the folders that are needed and move files by extension. Use these groups:
   Images (png jpg jpeg gif heic webp svg), Documents (pdf doc docx txt md pages rtf), Spreadsheets (xls xlsx csv numbers),
   Archives (zip tar gz rar 7z dmg pkg), Audio (mp3 wav m4a flac), Video (mp4 mov mkv avi), Code (py js ts html css json sh).
   Use `mv -n` so nothing is ever overwritten, and only touch files directly inside the folder, never subfolders.
4. Never delete anything. Leave files with other extensions where they are.
5. Say how many files moved and into which folders.
"""

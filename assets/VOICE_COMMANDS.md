# 🎙️ Aven Voice Commands Reference Guide

Start each command with the wake phrase (e.g. *"Hey Aven, open VS Code"*). Saying just *"Hey Aven"* gives you a few seconds to say the command. After a command Aven stays awake: keep giving commands without the wake phrase. It stops listening after 20 quiet seconds, or when you say *"that's all"* (Settings → General → **Stay awake after a command**).

- **Chain commands** with *then*: *"open Safari and then take a screenshot"*, *"mute, then lock screen"*.
- **Stop anything** with *"stop"*, *"cancel"* or *"never mind"*.
- **Type instead of talking** in **Settings → Commands**: the box at the top runs anything you could say.
- **With an AI brain**, anything not listed here goes to Aven's agent, which plans the steps itself (*"find the three biggest files in Downloads and tell me their names"*).

---

## 📱 1. Applications & Websites

| Voice Command | Action |
| :--- | :--- |
| `open vs code` / `launch vs code` | Opens Visual Studio Code |
| `open web browser` / `open chrome` | Opens Google Chrome |
| `open safari` / `open terminal` | Opens Safari / Terminal |
| `open docker` / `open postman` | Opens Docker / Postman |
| `open figma` / `open notion` | Opens Figma / Notion |
| `open xcode` / `open slack` | Opens Xcode / Slack |
| `open activity monitor` / `task manager` | Opens Activity Monitor |
| `open calculator` / `notes` / `calendar` | Opens macOS native utility apps |
| `open chatgpt` / `open claude` / `open gemini` | Opens AI web dashboards |
| `open youtube` / `open facebook` / `open github` | Opens web platforms directly |
| `quit <app>` (e.g., `quit vs code`) | Completely quits application process (**`Cmd + Q`**) |
| `close <app>` (e.g., `close vs code`, `close window`) | Closes the current window/tab (**`Cmd + W`**) |

---

## 🪟 2. Window & Desktop Management

| Voice Command | Action |
| :--- | :--- |
| `close window` / `close tab` / `close this` | Closes active window/tab (**`Cmd + W`**) |
| `minimize window` / `minimize` | Minimizes active window (**`Cmd + M`**) |
| `fullscreen` / `maximize window` | Toggles macOS fullscreen (**`Cmd + Ctrl + F`**) |
| `show desktop` | Clears all windows to show desktop (**`F11`**) |

---

## ⚙️ 3. System & Utilities

| Voice Command | Action |
| :--- | :--- |
| `take a screenshot` / `screenshot` | Captures high-res screen & saves to your Desktop |
| `battery` / `check battery` / `battery level` | Reads battery % and charging status aloud |
| `what time is it` / `current time` | Reads current local time |
| `what date is it` / `today's date` / `what day is it` | Reads today's date |
| `empty trash` | Empties macOS Trash bin |
| `lock screen` / `lock my mac` | Locks your Mac (**`Ctrl + Cmd + Q`**) |
| `sleep` / `go to sleep` / `put my mac to sleep` | Puts your Mac to sleep |

---

## 🔊 4. Volume, Brightness & Media

| Voice Command | Action |
| :--- | :--- |
| `volume up` / `louder` | Increases Mac volume (+10%) |
| `volume down` / `softer` | Decreases Mac volume (-10%) |
| `mute` / `silence` | Mutes audio completely |
| `unmute` | Restores audio output |
| `brighter` / `brightness up` | Increases display brightness |
| `dimmer` / `brightness down` | Decreases display brightness |
| `play <song/artist>` | Plays track on Apple Music or Spotify |
| `pause music` / `resume music` / `play pause` | Toggles media playback |
| `next song` / `next track` / `skip song` | Skips to next track |
| `previous song` / `previous track` | Plays previous track |

---

## 🌐 5. Web, YouTube & Facebook Search

| Voice Command | Action |
| :--- | :--- |
| `browser search <query>` / `search browser for <query>` / `open browser and search <query>` | Searches Google directly in your browser |
| `google search <query>` / `search google for <query>` / `search <query>` | Searches Google directly in your browser |
| `youtube search <query>` / `search youtube for <query>` / `open youtube and search <query>` | Opens YouTube search results (`youtube.com/results?search_query=...`) |
| `play <video> on youtube` / `search <query> on youtube` | Searches YouTube directly for the video |
| `facebook search <query>` / `search facebook for <query>` / `open facebook and search <query>` | Opens Facebook search results (`facebook.com/search/top/?q=...`) |
| `search <name> on facebook` / `find <name> on facebook` | Searches Facebook directly |
| `what's on my screen` / `read screen` | Analyzes active screen with Vision LLM |

---

## 🖥️ 6. Autonomous Computer Use & Automation

| Voice Command | Action |
| :--- | :--- |
| `click <button/text>` | Vision agent finds element on screen and clicks it |
| `scroll down` / `scroll up` | Scrolls active window |
| `run <terminal command>` | Runs command via Shell Executor with safety check |
| `create file <name>` | Creates a new file via File Manager |
| `list files` | Lists directory contents |
| `remind me in <minutes> to <task>` | Sets a scheduled reminder |
| `move file <name> to <folder>` / `copy file <name> to <folder>` | Moves or copies a file |
| `message <name> on whatsapp saying <text>` / `text <name> <text>` | Sends a message (asks before sending) |
| `water reminder` | Dedicated hydration timer fires every 45 minutes |

---

## 🧑 7. Daily Life Tools

| Voice Command | Action |
| :--- | :--- |
| `set a timer for 5 minutes` / `timer for half an hour` | Background timer with voice + notification alarm |
| `cancel the timer` | Cancels all running timers |
| `remind me in 10 minutes to go outside` / `tell me to go outside in 10 minutes` | Speaks the reminder after 10 minutes |
| `remind me in 30 seconds to…` / `in an hour` / `at 9 pm` / `tomorrow at 8` / `this evening` | Reminders understand seconds, spoken numbers, clock times and tomorrow |
| `tell me to go outside 10 minutes later` / `go outside 10 minutes later` | Same reminder using "N minutes later" phrasing |
| `what's the weather` / `weather in Delhi` | Live weather (no API key) |
| `take a note buy milk` / `read my notes` / `clear my notes` | Quick notes |
| `add call mom to my to do list` / `read my to do list` / `clear my to do list` | To-do list |
| `what is 15% of 800` / `what's 25 times 4` | Instant offline calculator |
| `how much disk space` / `check wifi` / `read clipboard` | System info |
| `tell me a joke` / `motivate me` | Fun & inspiration |

## 🗂️ 8. Browser Tabs

| Voice Command | Action |
| :--- | :--- |
| `new tab` / `reopen closed tab` | Cmd+T / Cmd+Shift+T |
| `next tab` / `previous tab` | Switch tabs |
| `refresh the page` | Cmd+R |
| `switch app` | Cmd+Tab |

---

## 🧑‍💼 9. Personal Assistant Suite & Smart Tools

| Voice Command | Action |
| :--- | :--- |
| `good morning` / `morning briefing` / `daily briefing` / `brief me` | Executive audio briefing: time, date, personalized greeting, top to-dos, note count, battery status, and quote of the day |
| `system health` / `system status` / `diagnostics` / `mac status` | Live offline Mac diagnostics: CPU load %, free RAM in GB, available disk space, and battery charging state |
| `dark mode` / `light mode` / `toggle dark mode` | Instantly switches macOS between Dark Mode and Light Mode appearance |
| `clean workspace` / `declutter` / `clear screen` | Minimizes and hides all inactive background windows (**`Cmd + Option + H`**) for focus |
| `snap window left` / `snap right` / `split screen left` | Dynamically snaps the frontmost window to the left half or right half of the screen |
| `maximize window` / `fullscreen window` | Snaps frontmost window to full desktop width and height |
| `pomodoro` / `start pomodoro` / `focus session` | Launches an automated 25-minute Pomodoro focus sprint with voice alert on completion |
| `network diagnostics` / `what is my ip` / `local ip` | Instant network check: Wi-Fi network SSID, local IP address, and internet connection |
| `my name is <name>` / `call me <name>` | Sets your personal preferred name in persistent memory |
| `who am i` / `what is my name` / `what do you remember about me` / `what do you know about me` | Recalls saved personal profile, facts, and preferences from memory |
| `open my profile` / `open myself.json` | Opens `myself.json` (free-form profile file) in your default editor; edits are picked up instantly |
| `remember that <fact>` / `don't forget that <fact>` | Commits custom facts, preferences, or secrets into persistent profile memory |
| `clear my memory` / `forget everything` | Wipes personal profile facts and starts fresh |
| `memo <text>` / `scratchpad <text>` | Instantly logs a timestamped memo directly to `~/Desktop/Aven_Scratchpad.txt` |
| `save clipboard to notes` / `note clipboard` | Copies active macOS clipboard content straight into your notes |
| `clear clipboard` / `empty clipboard` | Wipes macOS clipboard content for privacy |
| `convert 100 USD to INR` / `100 EUR to USD` | Currency converter at today's live rate (a built-in table is used when offline) |
| `convert 25 celsius to fahrenheit` / `75 fahrenheit to celsius` | Instant temperature converter |
| `convert 10 miles to km` / `5 feet to cm` | Instant distance and length converter |
| `convert 50 kg to lbs` / `100 pounds to kg` | Instant weight converter |

---

## 🤖 10. OpenJarvis & Reminders

| Voice Command | Action |
| :--- | :--- |
| `hey aven` (on its own) | Aven answers “Yes, Boss?”, “Listening, Sir.”, “I'm here, Boss.” or “Go ahead.”, then listens for the command |
| `stop` / `aven stop` (during the eye-rest count) | Mutes the 1-to-20 count; the 20 seconds keep running and Aven still says when time is up |
| `ask jarvis to <request>` / `tell jarvis to <request>` | Sends the request to OpenJarvis and speaks the answer when it's done (Settings → OpenJarvis must be on) |
| `run openjarvis doctor` / `ask jarvis status` | Runs `jarvis doctor` and reads out the result |
| `run openjarvis <command>` (e.g. `run openjarvis skill install hermes:arxiv`) | Runs any `jarvis` CLI command and reads out the result |
| `deep research on <topic>` | OpenJarvis's `deep_research` agent researches the topic with sources; Aven speaks a short summary and the full report appears in the panel |
| `analyze these documents …` / `summarize my files …` | OpenJarvis's `deep_research` agent reads and summarizes your documents |
| `write and run a script that <task>` | OpenJarvis's `native_openhands` agent writes and runs Python code (Aven asks you to confirm first) |
| `stop` (while OpenJarvis works) | Cancels the running OpenJarvis job |

---

## 🎤 Voice Recognition Troubleshooting

Run the live mic tester to see exactly what Aven hears:

```bash
python3 scripts/mic_test.py
```

- Aven uses **Silero neural VAD**: background noise and fans are ignored, and quiet voices are boosted automatically.
- You can pause mid-sentence ("open … YouTube"). Aven waits up to 6s for the rest.
- Tuning (in `.env`): `END_SILENCE_SECONDS=1.0` (raise it if you get cut off), `VAD_START_PROB=0.5` (lower it if soft speech is missed).

<!-- command-library -->

# 📚 Command library (510 commands)

Generated from `src/commands` by `scripts/gen_command_docs.py`. Each row shows example phrases; most commands accept many more wordings, and "please" / "can you" are fine.

## System Settings

| Voice Command | Action |
| :--- | :--- |
| `open <pane> settings` (e.g. `open wifi settings`) | Opens a System Settings pane: wifi, bluetooth, network, vpn, notifications, sound, focus, screen time, general, appearance, accessibility, control center, siri, spotlight, privacy, desktop dock, displays, wallpaper, battery, lock screen, touch id, users, internet accounts, game center, keyboard, mouse, trackpad, printers, software update, storage, about, date time, language, sharing, airdrop, time machine, startup disk, login items, apple id, family, wallet, transfer reset, headphones, game controllers |

## System Controls

| Voice Command | Action |
| :--- | :--- |
| `turn on wifi` / `wifi on` | Turn Wi-Fi on |
| `turn off wifi` / `wifi off` | Turn Wi-Fi off |
| `turn on bluetooth` / `bluetooth on` | Turn Bluetooth on |
| `turn off bluetooth` / `bluetooth off` | Turn Bluetooth off |
| `list bluetooth devices` | List paired Bluetooth devices |
| `connect to my airpods` / `disconnect my headphones` | Connect or disconnect a paired Bluetooth device by name |
| `max volume` / `volume to maximum` | Set the volume to maximum |
| `volume to half` / `medium volume` | Set the volume to half |
| `low volume` / `volume to minimum` | Set the volume low |
| `set volume to 50` / `volume 30 percent` | Set the volume to an exact level |
| `increase volume by 20` / `volume down 10` | Raise or lower the volume by an amount |
| `what is the volume` / `volume level` | Tell the current volume |
| `set microphone volume to 80` | Set the microphone input level |
| `turn off the display` / `screen off` | Turn the display off |
| `start screen saver` | Start the screen saver |
| `restart my mac` | Restart the Mac (asks first) *(needs App Automation)* |
| `shut down my mac` | Shut the Mac down (asks first) *(needs App Automation)* |
| `log out` | Log out of the Mac (asks first) *(needs App Automation)* |
| `keep my mac awake for 2 hours` / `stay awake` | Keep the Mac awake for a while (default one hour) |
| `stop keeping my mac awake` / `allow sleep` | Stop keeping the Mac awake |
| `hide the dock` | Hide the Dock automatically *(needs App Automation)* |
| `show the dock` | Keep the Dock always visible *(needs App Automation)* |
| `screenshot to clipboard` | Take a screenshot straight to the clipboard |
| `screenshot an area` / `area screenshot` | Screenshot an area you drag with the mouse |
| `screenshot this window` | Screenshot one window you click |
| `screenshot in 5 seconds` | Take a screenshot after a countdown |
| `quit all apps` | Quit every open app (asks first) |
| `restart safari` / `relaunch finder` | Quit an app and open it again |

## Folders & Files

| Voice Command | Action |
| :--- | :--- |
| `show hidden files` / `hide hidden files` | Show or hide hidden files in Finder |
| `eject all disks` | Eject all external disks *(needs App Automation)* |
| `open the last screenshot` | Open the most recent screenshot |
| `open downloads folder` | Open the Downloads folder in Finder |
| `open documents folder` | Open the Documents folder in Finder |
| `open desktop folder` | Open the Desktop folder in Finder |
| `open home folder` | Open the Home folder in Finder |
| `open applications folder` | Open the Applications folder in Finder |
| `open pictures folder` | Open the Pictures folder in Finder |
| `open movies folder` | Open the Movies folder in Finder |
| `open music folder` | Open the Music folder in Finder |
| `open icloud folder` | Open the Icloud folder in Finder |
| `open utilities folder` | Open the Utilities folder in Finder |
| `open library folder` | Open the Library folder in Finder |
| `open the trash` | Open the Trash *(needs App Automation)* |
| `open airdrop` | Open AirDrop |
| `new finder window` | Open a new Finder window *(needs App Automation)* |
| `create a folder called projects` / `make a new folder named invoices in documents` | Create a new folder (on the Desktop unless you say where) |
| `open my last download` / `show the latest download` | Show or open the most recent download |
| `open the invoices folder` | Open any folder by name (searches Home, Desktop, Documents, Downloads) |
| `how big is my downloads folder` | Tell how big a standard folder is |

## Mac Information

| Voice Command | Action |
| :--- | :--- |
| `uptime` / `how long has my mac been on` | How long the Mac has been running |
| `cpu usage` | Current processor usage |
| `memory usage` / `how much ram is free` | Current memory (RAM) usage |
| `what is using my cpu` / `why is my mac slow` | Which apps use the most processor |
| `what is using my memory` | Which apps use the most memory |
| `what macos version am i running` | The installed macOS version |
| `what mac do i have` / `mac specs` | Mac model, chip and memory |
| `what is my computer name` | The Mac's name and your user name |
| `what is my screen resolution` | The screen resolution |
| `battery health` | Battery health and charge cycles |
| `how long will my battery last` | Battery time remaining |
| `is the internet working` / `am i online` | Check whether the internet works |
| `what is my public ip` | Your public IP address *(online)* |
| `run a speed test` / `how fast is my internet` | Measure internet speed (about 15 seconds) *(online)* |
| `ping google.com` | Ping a website and report the delay *(online)* |
| `what apps are running` | List the apps that are open |
| `which app am i in` | Which app is in front |

## Keyboard & Shortcuts

| Voice Command | Action |
| :--- | :--- |
| `copy` / `copy that` | Copy the selection (⌘C) *(needs Mac Control)* |
| `paste` / `paste it here` | Paste (⌘V) *(needs Mac Control)* |
| `cut` / `cut that` | Cut the selection (⌘X) *(needs Mac Control)* |
| `undo` / `undo that` | Undo (⌘Z) *(needs Mac Control)* |
| `redo` | Redo (⇧⌘Z) *(needs Mac Control)* |
| `select all` | Select everything (⌘A) *(needs Mac Control)* |
| `save` / `save the file` | Save the document (⌘S) *(needs Mac Control)* |
| `save as` | Save as… (⇧⌘S) *(needs Mac Control)* |
| `find on page` / `open find` | Find in the page or document (⌘F) *(needs Mac Control)* |
| `print` / `print this page` | Print (⌘P) *(needs Mac Control)* |
| `bold` / `make it bold` | Bold (⌘B) *(needs Mac Control)* |
| `italic` / `make it italic` | Italic (⌘I) *(needs Mac Control)* |
| `underline` / `underline that` | Underline (⌘U) *(needs Mac Control)* |
| `delete word` / `delete the last word` | Delete the previous word (⌥⌫) *(needs Mac Control)* |
| `delete line` | Delete to the start of the line (⌘⌫) *(needs Mac Control)* |
| `go to start of line` | Jump to the start of the line (⌘←) *(needs Mac Control)* |
| `go to end of line` | Jump to the end of the line (⌘→) *(needs Mac Control)* |
| `new line` | Start a new line (Return) *(needs Mac Control)* |
| `emoji picker` / `show emojis` | Open the emoji picker (⌃⌘Space) *(needs Mac Control)* |
| `new window` / `open a new window` | Open a new window (⌘N) *(needs Mac Control)* |
| `new document` | Create a new document (⌘N) *(needs Mac Control)* |
| `incognito window` / `open a private window` | Open a private / incognito window (⇧⌘N) *(needs Mac Control)* |
| `close all windows` | Close every window of the app (⌥⌘W) *(needs Mac Control)* |
| `hide this app` / `hide it` | Hide the current app (⌘H) *(needs Mac Control)* |
| `minimize all windows` | Minimize all windows of the app (⌥⌘M) *(needs Mac Control)* |
| `next window` | Switch to the app's next window (⌘`) *(needs Mac Control)* |
| `app settings` / `open preferences` | Open the current app's settings (⌘,) *(needs Mac Control)* |
| `spotlight` / `open spotlight` | Open Spotlight search (⌘Space) *(needs Mac Control)* |
| `force quit menu` | Open the Force Quit window (⌥⌘Esc) *(needs Mac Control)* |
| `app windows` / `show all windows` | Show all windows of this app (⌃↓) *(needs Mac Control)* |
| `open file` | Open a file (⌘O) *(needs Mac Control)* |
| `record my screen` / `screen recording` | Open the screenshot & screen recording toolbar (⇧⌘5) *(needs Mac Control)* |
| `address bar` | Focus the address bar (⌘L) *(needs Mac Control)* |
| `bookmark this page` | Bookmark this page (⌘D) *(needs Mac Control)* |
| `show history` / `open browser history` | Open browser history (⌘Y) *(needs Mac Control)* |
| `developer tools` / `open dev tools` | Open developer tools (⌥⌘I) *(needs Mac Control)* |
| `view source` | View the page source (⌥⌘U) *(needs Mac Control)* |
| `hard refresh` | Reload ignoring the cache (⇧⌘R) *(needs Mac Control)* |
| `stop loading` | Stop the page loading (⌘.) *(needs Mac Control)* |
| `zoom in` / `make it bigger` | Zoom in (⌘+) *(needs Mac Control)* |
| `zoom out` / `make it smaller` | Zoom out (⌘−) *(needs Mac Control)* |
| `actual size` / `reset zoom` | Reset zoom to actual size (⌘0) *(needs Mac Control)* |
| `first tab` | Go to the first tab (⌘1) *(needs Mac Control)* |
| `go to the last tab` | Go to the last tab (⌘9) *(needs Mac Control)* |
| `close tab` | Close the current tab (⌘W) *(needs Mac Control)* |
| `browser downloads` | Open Safari's downloads list (⌥⌘L) *(needs Mac Control)* |
| `scroll to the top` | Scroll to the top (⌘↑) *(needs Mac Control)* |
| `scroll to the bottom` | Scroll to the bottom (⌘↓) *(needs Mac Control)* |
| `next field` | Move to the next field (Tab) *(needs Mac Control)* |
| `previous field` | Move to the previous field (⇧Tab) *(needs Mac Control)* |
| `press enter` / `press escape` / `hit tab twice` | Press a single key, optionally several times *(needs Mac Control)* |
| `press command shift p` / `press control c` / `press command and k` | Press any key combination *(needs Mac Control)* |
| `type weather in dhaka and press enter` | Type text, then press Return *(needs Mac Control)* |
| `type hello world` / `type out see you tomorrow` | Type text into the current app *(needs Mac Control)* |
| `go to tab 3` / `switch to the second tab` | Jump to tab number 1–8 (⌘1…⌘8) *(needs Mac Control)* |

## Apps: Calendar, Mail, Notes & More

| Voice Command | Action |
| :--- | :--- |
| `what's on my calendar today` / `do i have any meetings tomorrow` | Read today's or tomorrow's calendar events *(needs App Automation)* |
| `add an event dentist tomorrow at 5 pm` / `schedule a meeting team sync today at 3:30 pm` | Add an event to Calendar *(needs App Automation)* |
| `add buy milk to my reminders` / `create an apple reminder call the bank` | Add an item to the Apple Reminders app *(needs App Automation)* |
| `read my apple reminders` / `what is on my reminders list` | Read open items from the Apple Reminders app *(needs App Automation)* |
| `create an apple note saying wifi password is on the router` / `write a note in apple notes saying call sam` | Create a note in the Apple Notes app *(needs App Automation)* |
| `do i have any new emails` / `check my mail` | Count unread emails in the Mail app *(needs App Automation)* |
| `compose an email` / `email john about the meeting` / `write an email to sam@example.com about lunch` | Start a new email |
| `what is john's phone number` / `find sara's email` | Look up a phone number or email in Contacts *(needs App Automation)* |
| `facetime mom` | Start a FaceTime call with a contact *(needs App Automation)* |
| `directions to the airport` / `navigate to central park from times square` | Get directions in Maps |
| `find coffee near me` / `show paris on the map` | Find a place in Maps |
| `run the shortcut morning routine` | Run one of your Shortcuts by name |
| `list my shortcuts` | List your Shortcuts |
| `what page am i on` | Tell which web page is open *(needs App Automation)* |
| `copy the link` | Copy the current page's link *(needs App Automation)* |
| `take a selfie` | Open Photo Booth to take a photo |
| `mission control` | Show Mission Control |
| `launchpad` / `show all my apps` | Show all apps (Launchpad / Apps) |

## Music & Media

| Voice Command | Action |
| :--- | :--- |
| `what's playing` / `what song is this` | Tell what song is playing *(needs App Automation)* |
| `shuffle on` / `turn off shuffle` | Turn shuffle on or off *(needs App Automation)* |
| `repeat this song` / `repeat off` | Turn repeat on or off *(needs App Automation)* |
| `restart this song` / `play it again` | Start the current song again *(needs App Automation)* |
| `skip forward 30 seconds` / `rewind 10 seconds` | Skip forward or back within the song *(needs App Automation)* |
| `set music volume to 40` | Set the music app's own volume *(needs App Automation)* |
| `play my workout playlist` | Play a playlist by name *(needs App Automation)* |
| `stop the music` | Stop the music completely *(needs App Automation)* |

## Routines & Chains

| Voice Command | Action |
| :--- | :--- |
| `start work mode` / `movie mode` / `run my bedtime routine` | Run a routine by name |
| `list my routines` | List your routines |
| `what does work mode do` | Hear what a routine does |
| `create a routine called study time that does set volume to 10 then dark mode then pomodoro` / `when i say gym time, play workout music then set a timer for 45 minutes` | Create a routine by voice |
| `add open spotify to my work mode routine` | Add a step to a routine |
| `delete the movie mode routine` | Delete a routine |
| `do that again` | Run your last command again |
| `every day at 9 am tell me the weather` / `every 2 hours check my mail` / `read the news every morning` | Run any command on a repeating schedule |
| `in 10 minutes turn off wifi` / `at 6 pm start movie mode` / `schedule lock screen in 30 minutes` | Run any command once, later |
| `what is scheduled` / `list my reminders` | Hear what is scheduled |
| `cancel the reminder about stretching` | Cancel a scheduled task or reminder by name |
| `cancel all my reminders` | Cancel every scheduled task and reminder (asks first) |

## Knowledge & Lookups

| Voice Command | Action |
| :--- | :--- |
| `wikipedia alan turing` / `what does wikipedia say about black holes` | Read a short Wikipedia summary *(online)* |
| `define serendipity` / `what does ephemeral mean` | Define a word *(online)* |
| `synonyms for happy` / `another word for important` | Find synonyms for a word *(online)* |
| `opposite of generous` | Find the opposite of a word *(online)* |
| `what rhymes with orange` | Find words that rhyme *(online)* |
| `translate good morning to spanish` / `how do you say thank you in japanese` | Translate a phrase into another language *(online)* |
| `will it rain today` / `do i need an umbrella tomorrow` | Will it rain today or tomorrow? *(online)* |
| `what is the weather tomorrow` / `tomorrow's forecast` | Tomorrow's weather forecast *(online)* |
| `weather for the week` / `three day forecast` | The next three days of weather *(online)* |
| `what time is sunrise` | Today's sunrise time *(online)* |
| `when is sunset` | Today's sunset time *(online)* |
| `what is the moon phase` | The current moon phase *(online)* |
| `what is the humidity` | Current humidity *(online)* |
| `how windy is it` | Current wind speed *(online)* |
| `how hot is it outside` / `is it cold outside` | What the temperature feels like *(online)* |
| `what is the uv index` | Current UV index *(online)* |
| `bitcoin price` / `how much is ethereum` | Live cryptocurrency price *(online)* |
| `apple stock price` / `stock price of tesla` | Open the live stock quote for a company or ticker *(online)* |
| `dollar to taka rate` / `how much is a euro in rupees` | Live exchange rate between two currencies *(online)* |
| `convert 250 euros to yen` / `how much is 5000 yen in dollars` | Convert an amount between currencies at today's rate *(online)* |
| `top stories on hacker news` / `tech news` | Top stories on Hacker News *(online)* |
| `on this day in history` | What happened on this day in history *(online)* |
| `tell me a random fact` / `teach me something new` | A random fact from the internet *(online)* |
| `where am i` | Roughly where you are (from your internet address) *(online)* |
| `tell me a fact about the number 42` | Trivia about a number *(online)* |

## Time & Dates

| Voice Command | Action |
| :--- | :--- |
| `what is the date` / `what day is it` | Today's date |
| `what day is tomorrow` | What day tomorrow or yesterday is |
| `what week is it` | The current week number |
| `what month is it` | The current month or year |
| `how many days are left in the year` | Day of the year and days left |
| `how many days are left in this month` | Days left in this month |
| `unix timestamp` | The current Unix timestamp |
| `how many days until christmas` / `when is easter` / `how long until friday` | Count the days until a date, weekday or holiday |
| `what day is december 25` / `what day of the week was 2000-01-01` | Which weekday a date falls on |
| `how many days between january 1 and march 15` | Days between two dates |
| `what is the date in 45 days` / `what time will it be in 3 hours` / `what was the date 2 weeks ago` | The date or time some amount from now, or ago |
| `how long until 5 pm` / `how many hours until midnight` | How long until a time of day |
| `is 2028 a leap year` | Whether a year is a leap year |
| `how many days in february` | How many days a month has |
| `how old is someone born in 1995` | Work out an age from a birth year or date |
| `what time is it in tokyo` / `time in london` | The time in another city or country |
| `time difference between dhaka and new york` | Time difference between two places |
| `start the stopwatch` / `time me` | Start the stopwatch |
| `check the stopwatch` / `how long has it been` | Check the stopwatch |
| `stop the stopwatch` | Stop the stopwatch |
| `reset the stopwatch` | Reset the stopwatch |
| `set an alarm for 7 am` / `wake me up at 6:30` | Set an alarm for a time of day |
| `wake me up in 20 minutes` | Set an alarm after a delay |

## Calculator & Converters

| Voice Command | Action |
| :--- | :--- |
| `square root of 144` / `cube root of 27` | Square root or cube root |
| `12 squared` / `2 to the power of 10` | Powers: squared, cubed, to the power of |
| `factorial of 6` | Factorial of a number |
| `is 97 a prime number` | Check whether a number is prime |
| `is 42 even or odd` | Check whether a number is even or odd |
| `what percent is 45 of 180` / `30 out of 120 as a percentage` | What percentage one number is of another |
| `percentage change from 80 to 100` | Percentage change between two numbers |
| `200 minus 15 percent` / `20 percent off 80` | Add or take a percentage (discounts, tax) |
| `average of 12 15 and 18` / `sum of 4 8 15 16 23 42` | Average of a list of numbers |
| `17 mod 5` | Remainder of a division |
| `round 3.14159 to 2 decimal places` | Round a number |
| `area of a circle with radius 5` | Area and circumference of a circle |
| `what is pi` | Mathematical constants |
| `convert 255 to binary` / `255 in hex` | Convert a number to binary, hex or octal |
| `binary 1010 to decimal` / `hex ff to decimal` | Convert binary, hex or octal to decimal |
| `2026 in roman numerals` | Convert a number to roman numerals |
| `roman numeral xiv` | Read a roman numeral |
| `15 percent tip on 60 dollars` / `tip on 85` | Work out a tip |
| `split 120 between 4 people` | Split a bill between people |
| `monthly payment on 20000 at 6 percent for 5 years` | Monthly payment on a loan |
| `bmi for 70 kg and 175 cm` | Body mass index |
| `convert 5 gallons to liters` / `how many ounces in a pound` / `60 mph in kmh` | Convert length, weight, volume, speed, data, time, area and energy |
| `convert 300 kelvin to celsius` | Convert Celsius, Fahrenheit and Kelvin |
| `generate a password` / `create a 24 character password` | Generate a strong password and copy it (never read aloud) |
| `generate a 6 digit pin` | Generate a random PIN and copy it |
| `generate a uuid` | Generate a UUID and copy it |
| `generate lorem ipsum` | Copy placeholder text (lorem ipsum) |
| `how do you spell necessary` / `spell rhythm` | Spell a word letter by letter |
| `how many letters in mississippi` | Count the letters in a word or phrase |
| `say hello backwards` | Say a word backwards |
| `is racecar a palindrome` | Check whether a word is a palindrome |
| `what is the 10th letter of the alphabet` | Position of a letter in the alphabet |

## Clipboard Tools

| Voice Command | Action |
| :--- | :--- |
| `make the clipboard uppercase` | Make the clipboard text UPPERCASE |
| `make the clipboard lowercase` | Make the clipboard text lowercase |
| `make the clipboard title case` | Make the clipboard text Title Case |
| `make the clipboard sentence case` | Make the clipboard text Sentence case |
| `clean up the clipboard` | Trim extra spaces and blank lines from the clipboard |
| `remove line breaks from the clipboard` | Join the clipboard into a single line |
| `sort the clipboard` | Sort the clipboard's lines alphabetically |
| `remove duplicates from the clipboard` | Remove duplicate lines from the clipboard |
| `reverse the clipboard lines` | Reverse the order of the clipboard's lines |
| `remove formatting from the clipboard` | Strip formatting from the clipboard (plain text) |
| `base64 encode the clipboard` | Base64-encode the clipboard |
| `base64 decode the clipboard` | Base64-decode the clipboard |
| `url encode the clipboard` | URL-encode the clipboard |
| `url decode the clipboard` | URL-decode the clipboard |
| `format the json on my clipboard` | Pretty-print JSON on the clipboard |
| `minify the json on my clipboard` | Minify JSON on the clipboard |
| `slugify the clipboard` | Turn the clipboard into a URL slug |
| `convert the clipboard to snake case` | Turn the clipboard into snake_case |
| `convert the clipboard to camel case` | Turn the clipboard into camelCase |
| `put quotes around the clipboard` | Wrap the clipboard in quotation marks |
| `extract the numbers from the clipboard` | Keep only the digits from the clipboard |
| `extract emails from the clipboard` | Extract email addresses from the clipboard |
| `extract links from the clipboard` | Extract links from the clipboard |
| `how many words are in my clipboard` / `word count` | Count words, characters and lines on the clipboard |
| `google my clipboard` | Search the web for what's on the clipboard |
| `open the link in my clipboard` | Open the link that's on the clipboard |
| `save the clipboard to a file` | Save the clipboard text to a file on the Desktop |
| `translate my clipboard to french` | Translate the clipboard text *(online)* |
| `define my clipboard` | Define the word on the clipboard *(online)* |
| `add up the numbers on my clipboard` | Work out the sum on the clipboard |
| `copy today's date` | Copy today's date |
| `copy the time` | Copy the current time |
| `copy a timestamp` | Copy a date-and-time stamp |
| `copy my ip address` | Copy this Mac's local IP address |
| `copy the file path` | Copy the path of the file selected in Finder |

## Agent, Skills & Memory

| Voice Command | Action |
| :--- | :--- |
| `which brain are you using` / `agent status` | Ask which AI brain Aven is using |
| `what skills do you have` | List the agent's skills |
| `open your memory file` / `edit the heartbeat checklist` | Open one of the agent's files to read or edit it |
| `open your workspace` / `open the skills folder` | Open the agent's workspace or skills folder in Finder |
| `what did i ask you today` | Recall what you asked Aven today |
| `turn on heartbeat` / `disable the heartbeat` | Turn the agent's periodic heartbeat on or off |
| `set heartbeat to every 15 minutes` | Change how often the heartbeat runs |
| `run a heartbeat now` | Run a heartbeat check right now |

## Websites & Search

| Voice Command | Action |
| :--- | :--- |
| `show me pictures of mount fuji` | Search for pictures of something |
| `go to example.org` / `open wikipedia dot org` | Open any web address |
| `is github down` | Check whether a website is up *(online)* |
| `search <site> for <anything>` (e.g. `search amazon for wireless headphones`) | Searches inside: amazon, wikipedia, github, stack overflow, reddit, twitter, linkedin, instagram, tiktok, pinterest, google maps, google images, google news, google scholar, bing, duckduckgo, spotify, npm, pypi, hugging face, arxiv, ebay, imdb, netflix, medium, quora, flipkart, daraz, aliexpress, app store, perplexity, chatgpt, wolfram alpha, soundcloud, twitch, booking, unsplash, docker hub, mdn |
| `new <thing>` (e.g. `new google doc`) | Creates it in your browser: google doc, google sheet, google slides, google form, meeting, calendar event, github repo, gist, figma file, notion page, codepen, canva design, google site, google keep note, replit, excalidraw |
| `open <site>` (e.g. `open claude`) | Opens the site: claude, gemini, perplexity, copilot, stackoverflow, amazon, ebay, wikipedia, google drive, google docs, google sheets, google slides, google calendar, google maps, google photos, google meet, google translate, google news, google keep, outlook, yahoo mail, proton mail, whatsapp web, telegram web, messenger, tiktok, pinterest, twitch, spotify web, soundcloud, prime video, disney plus, hulu, imdb, medium, quora, hacker news, product hunt, dev to, gitlab, bitbucket, npm, pypi, docker hub, hugging face, kaggle, colab, leetcode, codepen, replit, vercel, netlify, cloudflare, aws, google cloud, azure, firebase, supabase, openrouter, google ai studio, canva, figma web, dribbble, behance, unsplash, trello, jira, asana, dropbox, onedrive, icloud, paypal, coursera, udemy, khan academy, duolingo, bbc, cnn, espn, cricbuzz, speedtest, booking, airbnb, uber, flipkart, daraz, aliexpress, wolfram alpha, archive, bing, duckduckgo |

## Chance & Decisions

| Voice Command | Action |
| :--- | :--- |
| `flip a coin` | Flip a coin |
| `roll a dice` / `roll two dice` / `roll a 20 sided die` | Roll one or more dice |
| `pick a number between 1 and 100` / `random number` | Pick a random number |
| `choose between pizza or burger` / `should i have tea or coffee` | Choose between options |
| `yes or no` | Answer yes or no at random |
| `magic 8 ball will i finish today` | Ask the magic 8 ball |
| `rock paper scissors rock` | Play rock paper scissors |
| `pick a card` | Draw a random playing card |
| `pick a random letter` | Pick a random letter or colour |

## Fun & Small Talk

| Voice Command | Action |
| :--- | :--- |
| `tell me a dad joke` | Tell a dad joke |
| `tell me a fun fact` | Tell a fun fact |
| `tell me a riddle` | Ask a riddle |
| `say a tongue twister` | Say a tongue twister |
| `ask me a trivia question` | Ask a trivia question |
| `would you rather` | Play would you rather |
| `compliment me` | Give a compliment |
| `give me an affirmation` | Say a daily affirmation |
| `tell me a story` | Tell a very short story |
| `sing happy birthday to sam` | Sing happy birthday |
| `count to 10` / `countdown from 5` | Count up or count down |
| `breathing exercise` | A one-minute breathing exercise |
| `repeat after me testing one two three` | Repeat words after you |
| `say that again` | Repeat the last thing Aven said |
| `hello` / `can you hear me` | Say hello |
| `how are you` | Ask how Aven is |
| `what is your name` | Ask who Aven is |
| `who made you` | Ask who made Aven |
| `thank you` | Say thank you |
| `goodbye` | Say goodbye |
| `good night` | Say good night |
| `i love you` | Friendly replies |
| `sorry` | Accept an apology |
| `are you a robot` | Questions about Aven |
| `what is the meaning of life` | The big questions |
| `what can you do` / `how many commands do you know` | Ask what Aven can do |

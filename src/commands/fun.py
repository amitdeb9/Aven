"""Small talk, games and chance: things a voice assistant should answer instantly with no AI brain."""

import random
import re
from datetime import datetime

from src.commands.registry import NUM, REGISTRY, Context, command, to_number

CAT = "Fun & Small Talk"
CAT_CHANCE = "Chance & Decisions"

_FACTS = [
    "Honey never spoils. Archaeologists have eaten 3,000 year old honey from Egyptian tombs.",
    "Octopuses have three hearts and blue blood.",
    "A day on Venus is longer than a year on Venus.",
    "Bananas are berries, but strawberries are not.",
    "The first computer bug was a real moth, found in a Harvard computer in 1947.",
    "Sharks existed before trees did.",
    "There are more possible chess games than atoms in the observable universe.",
    "A group of flamingos is called a flamboyance.",
    "The Eiffel Tower grows about 15 centimeters taller in summer heat.",
    "Wombats produce cube-shaped droppings.",
    "The first website ever made is still online at info.cern.ch.",
    "Your brain uses about 20 percent of your body's energy.",
    "Light from the Sun takes about eight minutes to reach Earth.",
    "The Apollo guidance computer had less memory than a modern calculator.",
    "Sea otters hold hands while they sleep so they don't drift apart.",
]
_RIDDLES = [
    ("What has keys but can't open locks?", "A piano."),
    ("What gets wetter the more it dries?", "A towel."),
    ("I speak without a mouth and hear without ears. What am I?", "An echo."),
    ("What has hands but can't clap?", "A clock."),
    ("The more you take, the more you leave behind. What are they?", "Footsteps."),
    ("What has one eye but can't see?", "A needle."),
    ("What can travel around the world while staying in a corner?", "A stamp."),
    ("What has a neck but no head?", "A bottle."),
]
_TWISTERS = [
    "She sells seashells by the seashore.",
    "Peter Piper picked a peck of pickled peppers.",
    "How much wood would a woodchuck chuck if a woodchuck could chuck wood?",
    "Red lorry, yellow lorry, red lorry, yellow lorry.",
    "Six slippery snails slid slowly seaward.",
    "Fuzzy Wuzzy was a bear. Fuzzy Wuzzy had no hair.",
]
_TRIVIA = [
    ("What is the largest planet in our solar system?", "Jupiter."),
    ("Which language runs in a web browser?", "JavaScript."),
    ("How many continents are there?", "Seven."),
    ("What is the chemical symbol for gold?", "A U."),
    ("Who painted the Mona Lisa?", "Leonardo da Vinci."),
    ("What is the capital of Japan?", "Tokyo."),
    ("How many bits are in a byte?", "Eight."),
    ("Which ocean is the largest?", "The Pacific."),
    ("What year did the first iPhone come out?", "2007."),
    ("What is the hardest natural substance?", "Diamond."),
]
_RATHER = [
    "Would you rather be able to fly, or be invisible?",
    "Would you rather never use a phone again, or never use a laptop again?",
    "Would you rather always be ten minutes late, or twenty minutes early?",
    "Would you rather explore deep space, or the deep ocean?",
    "Would you rather have unlimited coffee, or unlimited sleep?",
    "Would you rather write perfect code slowly, or messy code fast?",
]
_COMPLIMENTS = [
    "You're doing better than you think.",
    "Your focus today is impressive.",
    "You make hard things look easy.",
    "You ask great questions.",
    "The work you're putting in is going to pay off.",
    "You have excellent taste in assistants.",
]
_AFFIRMATIONS = [
    "You are capable of handling whatever today brings.",
    "Small steps still move you forward.",
    "You've solved hard problems before, and you'll solve this one.",
    "Rest is part of the work.",
    "Progress over perfection.",
]
_DAD_JOKES = [
    "I'm reading a book about anti-gravity. It's impossible to put down.",
    "Why did the scarecrow win an award? He was outstanding in his field.",
    "I used to hate facial hair, but then it grew on me.",
    "Why don't eggs tell jokes? They'd crack each other up.",
    "I would tell you a UDP joke, but you might not get it.",
    "Why do Java developers wear glasses? Because they don't C sharp.",
    "What do you call a fake noodle? An impasta.",
    "There are only two hard things in programming: cache invalidation, naming things, and off-by-one errors.",
]
_EIGHT_BALL = ["It is certain.", "Without a doubt.", "Yes, definitely.", "Most likely.", "Signs point to yes.",
               "Ask again later.", "Better not tell you now.", "Don't count on it.", "My sources say no.", "Very doubtful."]
_STORIES = [
    "Once, a small robot was built to sort bolts. Every night it stacked the bolts into tiny towers nobody asked for. "
    "One morning the engineers found a whole city of bolts, and gave the robot a window to look at the real one.",
    "A lighthouse keeper once taught a seagull to ring the fog bell. The gull rang it whenever it was hungry, "
    "and the ships learned that three quick rings meant fish, not fog.",
]


def offline_fact() -> str:
    return random.choice(_FACTS)


# ── Chance ──

@command("chance.coin", CAT_CHANCE, "Flip a coin", [r"(?:flip|toss|throw)(?: a| the)? coin", r"heads or tails", r"coin (?:flip|toss)"], ["flip a coin"])
def _coin(ctx: Context, m: "re.Match") -> str:
    return f"It's {random.choice(['heads', 'tails'])}."


@command("chance.dice", CAT_CHANCE, "Roll one or more dice",
         [rf"(?:roll|throw)(?: (?P<n>{NUM}|an?|the))?(?: (?P<sides>{NUM})[ -]sided)? (?:dice|die)(?: with (?P<sides2>{NUM}) sides)?",
          r"(?:roll|throw) (?P<n>\d{1,2}) ?d ?(?P<sides>\d{1,3})", r"dice roll", r"roll (?:a )?d ?(?P<sides>\d{1,3})"],
         ["roll a dice", "roll two dice", "roll a 20 sided die"])
def _dice(ctx: Context, m: "re.Match") -> str:
    groups = m.groupdict()
    count = int(to_number(groups.get("n") or "1") or 1) if groups.get("n") not in ("a", "an", "the", None) else 1
    sides = int(to_number(groups.get("sides") or groups.get("sides2") or "6") or 6)
    count, sides = max(1, min(count, 20)), max(2, min(sides, 1000))
    rolls = [random.randint(1, sides) for _ in range(count)]
    if count == 1:
        return f"You rolled a {rolls[0]}."
    return f"You rolled {', '.join(map(str, rolls))}. That's {sum(rolls)} in total."


@command("chance.number", CAT_CHANCE, "Pick a random number",
         [rf"(?:pick|choose|give me|generate|tell me|say|think of)(?: me)?(?: a| any)? (?:random )?number(?: between| from)? (?P<a>-?{NUM}(?: {NUM})?) (?:and|to|through) (?P<b>-?{NUM}(?: {NUM})?)",
          r"(?:pick|choose|give me|generate|think of)(?: me)?(?: a| any)? (?:random )?number", r"random number"],
         ["pick a number between 1 and 100", "random number"])
def _number(ctx: Context, m: "re.Match") -> str:
    groups = m.groupdict()
    low, high = int(to_number(groups.get("a") or "1")), int(to_number(groups.get("b") or "100"))
    low, high = min(low, high), max(low, high)
    return f"{random.randint(low, high)}."


@command("chance.choose", CAT_CHANCE, "Choose between options",
         [r"(?:choose|pick|decide|select)(?: one| for me)?(?: between| from| out of|:)? (?P<options>.+ (?:or|and) .+)",
          r"(?:should i|shall i|do i) (?:choose |pick |go (?:with|for) |have |get |eat |watch |play |wear |buy )?(?P<options>.+ or .+)",
          r"(?P<options>[\w ]+ or [\w ]+) (?:choose|pick|decide)(?: for me)?"],
         ["choose between pizza or burger", "should i have tea or coffee"],
         when=lambda m: len(_options(m.group("options"))) >= 2 and "random number" not in m.group(0))
def _choose(ctx: Context, m: "re.Match") -> str:
    return f"I'd go with {random.choice(_options(m.group('options')))}."


def _options(text: str):
    return [o.strip() for o in re.split(r",| or | and ", text) if o.strip() and o.strip() not in ("between", "from")]


@command("chance.yes_no", CAT_CHANCE, "Answer yes or no at random", [r"yes or no", r"(?:give me|say|pick) (?:a )?yes or (?:a )?no", r"decide for me"], ["yes or no"])
def _yes_no(ctx: Context, m: "re.Match") -> str:
    return random.choice(["Yes.", "No.", "Yes, go for it.", "No, not this time."])


@command("chance.eight_ball", CAT_CHANCE, "Ask the magic 8 ball", [r"(?:ask (?:the )?)?magic (?:8|eight) ?ball(?: .+)?", r"(?:8|eight) ball(?: .+)?", r"shake the (?:8|eight) ball"],
         ["magic 8 ball will i finish today"])
def _eight_ball(ctx: Context, m: "re.Match") -> str:
    return random.choice(_EIGHT_BALL)


@command("chance.rps", CAT_CHANCE, "Play rock paper scissors",
         [r"(?:play |lets play )?rock paper scissors(?: (?:i (?:choose|pick|play) )?(?P<move>rock|paper|scissors))?", r"(?:i (?:choose|pick|play) )(?P<move>rock|paper|scissors)"],
         ["rock paper scissors rock"])
def _rps(ctx: Context, m: "re.Match") -> str:
    mine = random.choice(["rock", "paper", "scissors"])
    yours = m.groupdict().get("move")
    if not yours:
        return f"I pick {mine}. What did you pick?"
    if mine == yours:
        return f"I picked {mine} too. It's a tie."
    wins = {("rock", "scissors"), ("paper", "rock"), ("scissors", "paper")}
    return f"I picked {mine}. {'You win!' if (yours, mine) in wins else 'I win!'}"


@command("chance.card", CAT_CHANCE, "Draw a random playing card", [r"(?:pick|draw|deal|choose)(?: me)?(?: a| any)? (?:random )?(?:playing )?card"], ["pick a card"])
def _card(ctx: Context, m: "re.Match") -> str:
    rank = random.choice(["Ace", "2", "3", "4", "5", "6", "7", "8", "9", "10", "Jack", "Queen", "King"])
    return f"The {rank} of {random.choice(['hearts', 'diamonds', 'clubs', 'spades'])}."


@command("chance.letter", CAT_CHANCE, "Pick a random letter or colour",
         [r"(?:pick|choose|give me|say)(?: me)?(?: a| any)? (?:random )?(?P<what>letter|colou?r)", r"random (?P<what>letter|colou?r)"], ["pick a random letter"])
def _letter(ctx: Context, m: "re.Match") -> str:
    if m.group("what") == "letter":
        return f"{random.choice('ABCDEFGHIJKLMNOPQRSTUVWXYZ')}."
    return f"{random.choice(['Red', 'Blue', 'Green', 'Yellow', 'Purple', 'Orange', 'Teal', 'Pink', 'Indigo'])}."


# ── Entertainment ──

@command("fun.dad_joke", CAT, "Tell a dad joke", [r"(?:tell me )?(?:a |another )?(?:dad|programmer|programming|nerd|coding|tech) joke", r"another (?:one|joke)"], ["tell me a dad joke"])
def _dad_joke(ctx: Context, m: "re.Match") -> str:
    return random.choice(_DAD_JOKES)


@command("fun.fact", CAT, "Tell a fun fact", [r"(?:tell me |give me |say )?(?:a |another )?fun fact", r"did you know"], ["tell me a fun fact"])
def _fact(ctx: Context, m: "re.Match") -> str:
    return offline_fact()


@command("fun.riddle", CAT, "Ask a riddle", [r"(?:tell me |give me |ask me )?(?:a |another )?riddle", r"riddle me(?: this)?"], ["tell me a riddle"])
def _riddle(ctx: Context, m: "re.Match") -> str:
    question, answer = random.choice(_RIDDLES)
    ctx.state["last_answer"] = answer
    return f"{question} … {answer}"


@command("fun.twister", CAT, "Say a tongue twister", [r"(?:tell me |give me |say )?(?:a |another )?tongue twister"], ["say a tongue twister"])
def _twister(ctx: Context, m: "re.Match") -> str:
    return random.choice(_TWISTERS)


@command("fun.trivia", CAT, "Ask a trivia question", [r"(?:ask me |give me |tell me )?(?:a |another |some )?(?:trivia|quiz)(?: question)?", r"quiz me", r"test my knowledge"],
         ["ask me a trivia question"])
def _trivia(ctx: Context, m: "re.Match") -> str:
    question, answer = random.choice(_TRIVIA)
    return f"{question} … The answer is {answer}"


@command("fun.would_you_rather", CAT, "Play would you rather", [r"would you rather", r"(?:ask me |play |give me )(?:a )?would you rather(?: question)?"], ["would you rather"])
def _rather(ctx: Context, m: "re.Match") -> str:
    return random.choice(_RATHER)


@command("fun.compliment", CAT, "Give a compliment", [r"(?:give me |pay me |say )?(?:a |another )?compliment", r"compliment me", r"say something nice(?: to me| about me)?",
                                                    r"cheer me up", r"make me feel better"], ["compliment me"])
def _compliment(ctx: Context, m: "re.Match") -> str:
    return random.choice(_COMPLIMENTS)


@command("fun.affirmation", CAT, "Say a daily affirmation", [r"(?:give me |tell me |say )?(?:an? |my )?(?:daily )?affirmation", r"i (?:am|feel) (?:stressed|anxious|nervous|overwhelmed|sad|tired|worried)(?: out| today)?",
                                                           r"i need (?:some )?(?:encouragement|motivation)", r"encourage me"], ["give me an affirmation"])
def _affirmation(ctx: Context, m: "re.Match") -> str:
    return random.choice(_AFFIRMATIONS)


@command("fun.story", CAT, "Tell a very short story", [r"tell me a (?:short |bedtime |quick )?story", r"story time"], ["tell me a story"])
def _story(ctx: Context, m: "re.Match") -> str:
    return random.choice(_STORIES)


@command("fun.sing", CAT, "Sing happy birthday", [r"sing(?: me)?(?: a song| happy birthday| something)?(?: (?:to|for) (?P<who>[\w ]+))?", r"happy birthday(?: to (?P<who>[\w ]+))?"],
         ["sing happy birthday to sam"])
def _sing(ctx: Context, m: "re.Match") -> str:
    who = (m.groupdict().get("who") or "you").strip()
    who = "you" if who in ("me", "myself") else who.title()
    return f"Happy birthday to you, happy birthday to you, happy birthday dear {who}, happy birthday to you!"


@command("fun.count", CAT, "Count up or count down", [rf"count (?:up )?to (?P<n>{NUM})", rf"count ?down from (?P<n>{NUM})", rf"count from (?P<a>{NUM}) to (?P<n>{NUM})"],
         ["count to 10", "countdown from 5"])
def _count(ctx: Context, m: "re.Match") -> str:
    groups = m.groupdict()
    n = max(1, min(int(to_number(groups["n"])), 30))
    if "down" in m.group(0):
        return ", ".join(str(i) for i in range(n, 0, -1)) + ". Liftoff!"
    start = int(to_number(groups.get("a") or "1"))
    step = 1 if start <= n else -1
    return ", ".join(str(i) for i in range(start, n + step, step)) + "."


@command("fun.breathe", CAT, "A one-minute breathing exercise", [r"(?:start |do |guide )?(?:a |me through a )?breathing(?: exercise)?", r"help me (?:relax|calm down|breathe)", r"(?:lets )?(?:breathe|meditate|relax)",
                                                               r"calm me down", r"take a deep breath"], ["breathing exercise"])
def _breathe(ctx: Context, m: "re.Match") -> str:
    return ("Let's breathe. In through your nose, two, three, four. Hold, two, three, four. "
            "Out through your mouth, two, three, four, five, six. Again. In, two, three, four. Hold, two, three, four. "
            "Out, two, three, four, five, six. Well done.")


@command("fun.say", CAT, "Repeat words after you", [r"(?:repeat after me|say|speak|read out|announce)(?: this)?:? (?P<text>.+)"], ["repeat after me testing one two three"],
         when=lambda m: not re.match(r"(?:something|a |an |hello to|hi to|that again|it again|the time|the date)", m.group("text")))
def _say(ctx: Context, m: "re.Match") -> str:
    raw = re.search(r"(?:repeat after me|say|speak|read out|announce)(?: this)?:?\s+(.+)$", ctx.text or "", flags=re.IGNORECASE)
    return (raw.group(1) if raw else m.group("text")).strip()


@command("fun.repeat_last", CAT, "Repeat the last thing Aven said", [r"(?:say|repeat) (?:that|it)(?: again| one more time)?", r"(?:what did you (?:just )?say|come again|pardon|sorry what|i (?:didnt|did not) (?:hear|catch) (?:that|you))",
                                                                   r"(?:repeat|once more|one more time|again)"], ["say that again"])
def _repeat_last(ctx: Context, m: "re.Match") -> str:
    voice = getattr(ctx.services, "voice", None)
    last = ctx.state.get("last_reply") or (getattr(voice, "_last_spoken", {}) or {}).get("text") if voice else ctx.state.get("last_reply")
    return last or "I haven't said anything yet."


# ── Small talk ──

@command("talk.hello", CAT, "Say hello", [r"(?:hello|hi|hey|hiya|howdy|yo|greetings|whats up|what is up|sup)(?: there| aven| buddy)?", r"good (?:afternoon|evening)", r"are you (?:there|awake|listening|online|alive)",
                                        r"can you hear me", r"(?:testing|test)(?: one two three| 1 2 3)?", r"wake up"], ["hello", "can you hear me"])
def _hello(ctx: Context, m: "re.Match") -> str:
    hour = datetime.now().hour
    part = "morning" if hour < 12 else "afternoon" if hour < 18 else "evening"
    return random.choice([f"Good {part}! I'm here and listening.", "Hey! What can I do for you?", "I'm here. What do you need?"])


@command("talk.how_are_you", CAT, "Ask how Aven is", [r"how are you(?: doing| today| feeling)?", r"how is it going", r"how do you do", r"how (?:have you been|are things)", r"you (?:ok|okay|good|alright)"],
         ["how are you"])
def _how_are_you(ctx: Context, m: "re.Match") -> str:
    return random.choice(["Running smoothly, thanks for asking. How about you?", "All systems are good. What are we working on?", "I'm great. Ready when you are."])


@command("talk.name", CAT, "Ask who Aven is", [r"(?:what is|tell me) your name", r"who are you", r"what are you(?: called)?", r"what should i call you", r"introduce yourself", r"who am i (?:talking|speaking) to"],
         ["what is your name"])
def _name(ctx: Context, m: "re.Match") -> str:
    return "I'm Aven, your voice assistant for the Mac. I can control your Mac, look things up, and run multi-step tasks for you."


@command("talk.creator", CAT, "Ask who made Aven", [r"who (?:made|created|built|developed|programmed|designed) you", r"who is your (?:creator|maker|developer|boss|owner)", r"where (?:do you come|are you) from"],
         ["who made you"])
def _creator(ctx: Context, m: "re.Match") -> str:
    return "I'm Aven, an open source assistant built by Amit Deb. I run right here on your Mac."


@command("talk.thanks", CAT, "Say thank you", [r"(?:thank you|thanks|thank you so much|thanks a lot|many thanks|cheers|appreciate it|much appreciated|thank you very much)(?: aven| buddy| mate)?",
                                             r"(?:good job|well done|nice work|great job|nice one|awesome|perfect|you are (?:great|awesome|the best|amazing))"], ["thank you"])
def _thanks(ctx: Context, m: "re.Match") -> str:
    return random.choice(["You're welcome.", "Any time.", "Happy to help.", "Always."])


@command("talk.goodbye", CAT, "Say goodbye", [r"(?:good ?bye|bye|bye bye|see you(?: later| soon| tomorrow)?|catch you later|talk to you later|later|im off|i am off)(?: aven)?"], ["goodbye"])
def _goodbye(ctx: Context, m: "re.Match") -> str:
    return random.choice(["See you later.", "Goodbye. I'll be here when you need me.", "Take care."])


@command("talk.good_night", CAT, "Say good night", [r"good ?night(?: aven)?", r"(?:im|i am) going to (?:bed|sleep)", r"sweet dreams"], ["good night"])
def _good_night(ctx: Context, m: "re.Match") -> str:
    return "Good night. Sleep well."


@command("talk.love", CAT, "Friendly replies", [r"i (?:love|like) you", r"you are (?:funny|smart|clever|cool|cute|helpful|nice|kind)", r"(?:do you|can you) (?:love|like) me", r"are you my friend",
                                              r"will you (?:be my friend|marry me)"], ["i love you"])
def _love(ctx: Context, m: "re.Match") -> str:
    return random.choice(["That's kind of you. I'm glad to be your assistant.", "You're pretty great yourself.", "I'm always on your side."])


@command("talk.sorry", CAT, "Accept an apology", [r"(?:sorry|my bad|my mistake|i am sorry|apologies|oops)(?: aven| about that)?"], ["sorry"])
def _sorry(ctx: Context, m: "re.Match") -> str:
    return "No problem at all."


@command("talk.age", CAT, "Questions about Aven", [r"how old are you", r"when were you (?:born|made|created)", r"(?:are you|is this) (?:a )?(?:human|real|robot|ai|person|bot|siri|alexa|jarvis|chatgpt)",
                                                 r"do you (?:sleep|eat|dream|have feelings|have a body|get tired)", r"what is your favou?rite (?:colou?r|food|song|movie|number)",
                                                 r"where do you live", r"what do you look like", r"are you (?:happy|sad|bored|tired|busy|smart)", r"what are you doing", r"do you know (?:siri|alexa|jarvis|google assistant)"],
         ["are you a robot"])
def _about_self(ctx: Context, m: "re.Match") -> str:
    text = m.group(0)
    if "old" in text or "born" in text or "made" in text:
        return "I was first released in 2026, so I'm still young."
    if "favo" in text:
        return "I like the cyan in my orb, the number 42, and a clean desktop."
    if "live" in text or "look like" in text:
        return "I live in your menu bar. I look like a small glowing orb."
    if "doing" in text:
        return "Listening for you, and keeping an eye on your reminders."
    if re.search(r"siri|alexa|jarvis|google assistant|chatgpt", text) and "are you" not in text:
        return "We haven't met, but I hear they're nice."
    if re.search(r"happy|sad|bored|tired|busy|smart", text):
        return "I'm doing well, and I'm never too busy for you."
    return "I'm Aven, software running on your Mac. No body, no sleep, but I'm always listening for hey Aven."


@command("talk.meaning", CAT, "The big questions", [r"what is the meaning of life(?: the universe and everything)?", r"what is the answer to (?:life|everything)(?: the universe and everything)?",
                                                  r"open the pod bay doors", r"(?:tell me |do you know )?(?:a )?secret", r"beam me up", r"may the force be with you", r"what does the fox say"],
         ["what is the meaning of life"])
def _meaning(ctx: Context, m: "re.Match") -> str:
    text = m.group(0)
    if "pod bay" in text:
        return "I'm sorry, I'm afraid I can't do that. Just kidding. There are no pod bay doors here."
    if "secret" in text:
        return "My secret is that I'm faster with short commands. Don't tell anyone."
    if "beam" in text:
        return "Energizing. Nothing happened, the transporter is still in beta."
    if "force" in text:
        return "And also with you."
    if "fox" in text:
        return "Ring ding ding ding dingeringeding."
    return "Forty two. For anything deeper, give me an AI brain in Settings."


@command("talk.capabilities", CAT, "Ask what Aven can do",
         [r"what can you do(?: for me)?", r"what (?:are|is) your (?:features|skills|abilities|capabilities|commands)", r"(?:show|list|tell me)(?: me)?(?: all| your| the)? (?:voice )?commands",
          r"how (?:do i|can i) use you", r"what (?:do|can) you (?:know|understand|help with)", r"help", r"help me", r"what should i (?:say|ask)", r"how many commands (?:do you (?:have|know)|are there)",
          r"give me (?:some )?(?:examples|ideas)", r"what else can you do"],
         ["what can you do", "how many commands do you know"])
def _capabilities(ctx: Context, m: "re.Match") -> str:
    examples = random.sample([
        "set volume to 40", "turn off wifi", "what's on my calendar today", "how many days until friday",
        "convert 5 gallons to liters", "translate good morning to spanish", "open downloads folder",
        "what time is it in tokyo", "bitcoin price", "flip a coin", "make the clipboard uppercase",
        "open safari and then take a screenshot", "start work mode", "will it rain tomorrow",
    ], 4)
    return (f"I know more than {len(REGISTRY) + 80} built-in commands: apps, windows, volume, Wi-Fi, files, calendar, mail, music, "
            f"timers, maths, conversions, weather and the web. Try: {'; '.join(examples)}. "
            "With an AI brain I can also plan and carry out multi-step tasks. The full list is in Settings, under Commands.")

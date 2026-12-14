"""All settings come from the .env file. Copy .env.example to .env and fill it in."""
import os
from dotenv import load_dotenv

load_dotenv()

def env(key, default=None):
    return os.getenv(key, default)

# Database: PostgreSQL when DATABASE_URL is set (postgresql://user:password@host:5432/name),
# otherwise the SQLite file DB_PATH
DATABASE_URL = env("DATABASE_URL", "")
DB_PATH = env("DB_PATH", "leads.db")

# Sending (SMTP)
SMTP_HOST = env("SMTP_HOST")
SMTP_PORT = int(env("SMTP_PORT", "587"))
SMTP_USER = env("SMTP_USER")
SMTP_PASS = env("SMTP_PASS")
FROM_NAME = env("FROM_NAME", "TalkSasa")
FROM_EMAIL = env("FROM_EMAIL", SMTP_USER)
DAILY_LIMIT = int(env("DAILY_LIMIT", "25"))         # start low, raise slowly
SEND_DELAY_SECONDS = int(env("SEND_DELAY_SECONDS", "90"))  # gap between emails
# First emails go to the highest need score first (targeting.py); a lead scored below
# MIN_SCORE, or not scored yet, is left waiting. Follow-ups don't depend on it.
MIN_SCORE = int(env("MIN_SCORE", "50"))
# Slots today's leads at or above MIN_SCORE can't fill go to the best waiting leads scored at
# least MIN_SCORE_FLOOR, so the daily limit isn't left unused. Set it to MIN_SCORE to stop that.
MIN_SCORE_FLOOR = int(env("MIN_SCORE_FLOOR", "40"))
# At most this many first emails a day to one industry, so a high-scoring industry doesn't
# take every slot. Slots no other industry can fill still go to it. 0 = no cap.
MAX_PER_INDUSTRY = int(env("MAX_PER_INDUSTRY", "0"))
# Bounce gate: sending pauses while more than BOUNCE_LIMIT_PERCENT of the companies emailed in
# the last BOUNCE_WINDOW_DAYS have bounced. It reopens by itself as those sends age out of the
# window. With fewer than BOUNCE_MIN_SENDS companies in the window there is too little to judge.
BOUNCE_LIMIT_PERCENT = float(env("BOUNCE_LIMIT_PERCENT", "3"))
BOUNCE_WINDOW_DAYS = int(env("BOUNCE_WINDOW_DAYS", "14"))
BOUNCE_MIN_SENDS = int(env("BOUNCE_MIN_SENDS", "20"))
# "true" lets each lead get two follow-ups without an answer: templates/followup/<industry>.txt
# FOLLOWUP_AFTER_DAYS business days after the first email, then templates/followup2/<industry>.txt
# FOLLOWUP_AFTER_DAYS business days after that. A first email is never sent twice.
FOLLOWUPS_APPROVED = env("FOLLOWUPS_APPROVED", "false").strip().lower() == "true"
FOLLOWUP_AFTER_DAYS = int(env("FOLLOWUP_AFTER_DAYS", "5"))

# Reading replies (IMAP)
IMAP_HOST = env("IMAP_HOST")
IMAP_USER = env("IMAP_USER", SMTP_USER)
IMAP_PASS = env("IMAP_PASS", SMTP_PASS)
# The mailbox replies were first read from. Mail read there is remembered by folder and UID
# alone; UIDs restart in every mailbox, so mail read in any other one is remembered with
# its account in front.
FIRST_IMAP_USER = env("FIRST_IMAP_USER", IMAP_USER)
POLL_MINUTES = int(env("POLL_MINUTES", "5"))

# AI classifier: "ollama" (local, free, open source) or "groq" (free tier API)
AI_PROVIDER = env("AI_PROVIDER", "ollama")
OLLAMA_URL = env("OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL = env("OLLAMA_MODEL", "qwen2.5:7b")
GROQ_API_KEY = env("GROQ_API_KEY")
GROQ_MODEL = env("GROQ_MODEL", "openai/gpt-oss-20b")      # labels replies (classifier.py)
# "false" = templates only: no AI opener and no AI-picked uses, so every email starts with
# the template's introduction and lists the first three uses for its industry in uses.yaml.
# The AI is then used for reply classification alone. "true" turns the AI slots back on.
USE_AI_OPENER = env("USE_AI_OPENER", "false").strip().lower() == "true"
# Writes openers and picks uses (personalise.py) when AI_PROVIDER is groq.
WRITER_MODEL = env("WRITER_MODEL", "llama-3.3-70b-versatile")
# Proposals (CRM, proposals.py) on Groq: their own key if set, so drafting doesn't use up the
# limits the bot's reply labels and openers need; and the models tried, in order, when
# WRITER_MODEL is rate-limited (each Groq model has its own limits).
GROQ_PROPOSAL_KEY = env("GROQ_PROPOSAL_KEY")
PROPOSAL_FALLBACK_MODEL = env("PROPOSAL_FALLBACK_MODEL", "openai/gpt-oss-20b,llama-3.3-70b-versatile")

# Telegram alerts
TELEGRAM_BOT_TOKEN = env("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = env("TELEGRAM_CHAT_ID")

# Business details used in emails
COMPANY = env("COMPANY", "TalkSasa Communications Ltd")
SENDER_NAME = env("SENDER_NAME", "Florence")
SENDER_PHONE = env("SENDER_PHONE", "")
WEBSITE = env("WEBSITE", "https://talksasa.com")
# PDF attached to every email. Path is relative to this folder. Empty = no attachment.
ATTACH_PDF = env("ATTACH_PDF", "TalkSasa_Overview.pdf")
PROFILE_URL = env("PROFILE_URL", "")  # optional, e.g. a company profile PDF or page
# Facts the A/B/C templates quote (rotation.py): the free test size ("500"), how long sender-name
# registration usually takes ("about a week") and the starting price ("KES 0.25"). No email
# goes out while any of these three is empty.
OFFER_FREE_SMS = env("OFFER_FREE_SMS", "").strip()
SETUP_TIME = env("SETUP_TIME", "").strip()
PRICE_FROM = env("PRICE_FROM", "").strip()
# Booking page for {booking_line} ("Or pick any time that suits you here: <link>"). Empty = no such line.
BOOKING_URL = env("BOOKING_URL", "").strip()
# Meeting times offered in {slot1} and {slot2}, Nairobi time, comma-separated
MEETING_TIMES = env("MEETING_TIMES", "10am,11:30am,2pm,3:30pm")

# Web search for discover.py (websearch.py): Tavily basic search, falling back to DuckDuckGo
# when the key is missing, Tavily fails or this month's TAVILY_MONTHLY_CAP calls are used.
# The cap is shared out by day: once today's share is used, discovery stops until tomorrow.
SEARCH_PROVIDER = env("SEARCH_PROVIDER", "duckduckgo").strip().lower()
TAVILY_API_KEY = env("TAVILY_API_KEY", "")
TAVILY_MONTHLY_CAP = int(env("TAVILY_MONTHLY_CAP", "900"))
# Of those, how many regulator-list imports (imports.py) always leave for discovery each month
TAVILY_DISCOVERY_RESERVE = int(env("TAVILY_DISCOVERY_RESERVE", "300"))
# New leads discover.py looks for in one run (python main.py discover, and the daily auto run),
# shared evenly across the niches approved and not paused in uses.yaml
DISCOVER_PER_DAY = int(env("DISCOVER_PER_DAY", "50"))

# Named-contact campaigns (campaigns.py, python main.py send-group FILE): at most this many emails a
# day per campaign, counted toward DAILY_LIMIT, from this name and address (the bot's own mailbox)
GROUP_DAILY_LIMIT = int(env("GROUP_DAILY_LIMIT", "10"))
GROUP_FROM_NAME = env("GROUP_FROM_NAME", "Mary from TalkSasa")
GROUP_FROM_EMAIL = env("GROUP_FROM_EMAIL", FROM_EMAIL or "")
# A campaign's entry gets its one follow-up this many working days after its first email
GROUP_FOLLOWUP_AFTER_DAYS = int(env("GROUP_FOLLOWUP_AFTER_DAYS", "4"))

# CRM email (crm.py, proposals.py). CRM_CC_EMAIL gets a copy (Cc) of every proposal and every
# email sent from the CRM, and the forward of each genuine reply to the bot's own emails
# (inbox.py). Empty = no Cc and no forwards. CRM_DRY_RUN=true records CRM emails, proposals
# and forwards but sends none of them. CRM_URL is the CRM's address, for the link in forwards.
CRM_CC_EMAIL = env("CRM_CC_EMAIL", "sales@talksasa.com").strip()
CRM_DRY_RUN = env("CRM_DRY_RUN", "false").strip().lower() in ("1", "true", "yes", "on")
CRM_URL = env("CRM_URL", "http://127.0.0.1:8000").strip().rstrip("/")
# CRM_MAILBOXES (email:password pairs) is deliberately not read here: mailboxes.py reads it
# from the environment each time it is needed, so the passwords are never kept in settings.

# LeadBot — bulk SMS outreach

Finds company emails, sends intro emails in small daily batches, reads replies, labels them with AI, and pings you on Telegram when someone is interested.

```
companies.csv → scrape → verify → send → inbox (AI label) → Telegram alert
```

## Setup (30 min)

```bash
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env              # then fill it in
python main.py init
```

**AI option A — Ollama (free, open source, local):** install from ollama.com, then `ollama pull qwen2.5:7b`. Set `AI_PROVIDER=ollama`.
**AI option B — Groq (free tier, no big PC needed):** get a key at console.groq.com. Set `AI_PROVIDER=groq` and `GROQ_API_KEY`.

**Telegram:** see the steps at the top of `notify.py`, then test with `python notify.py`.

**Test the AI:** `python classifier.py` runs 5 sample replies (including Swahili) and prints the labels.

## Daily use

```bash
python main.py scrape companies.csv   # add leads from your own list
python main.py discover sacco --max 5 # or find leads by web search (see discover.py)
python main.py discover-log            # what discovery did per niche each day
python main.py clean-leads             # leads to exclude: directories, events... (add --apply to do it)
python main.py names                  # company names before/after (the bot saves them itself)
python main.py verify                 # drop dead domains
python main.py prepare                # get leads ready for first emails (the bot does this after 5pm)
python main.py send --dry-run         # read 3 sample emails first
python main.py preview                # one email, plain and HTML versions
python main.py send                   # send today's batch (DAILY_LIMIT)
python main.py watch                  # leave running; alerts you on replies
python main.py stats
python main.py ai-usage               # today's AI calls and tokens, by model and feature (labels, openers, proposals...)
python main.py contacts --recent 50   # how many leads got a named contact, by title and confidence
python main.py contacts --reread --limit 50   # read waiting leads' sites again for contacts (best first; stop and rerun any time)
python main.py list-addresses --limit 50   # CBK/imported leads: use an address their own site publishes today
python main.py import-all --dry-run         # regulators' lists (SASRA, CBK, WASREB, IRA, EARB, CMA): what each would add
python main.py import-list earb gazette.pdf --niche proptech   # one list, a PDF or a web page with a table
python main.py bounces 30             # bounces in the last 30 days: by email type, lead source, step; top reasons
python main.py export                 # leads.csv, events.csv, replies.csv (join on lead_id)
python main.py auto                   # or leave this running: sends at 9am, tops up until 5pm, prepares leads after 5pm (resumes after a restart)
streamlit run dashboard.py            # optional dashboard
```

To run unattended on Linux, add to crontab:
```
0 9 * * 1-5  cd /path/to/leadbot && venv/bin/python main.py send
*/5 * * * *  cd /path/to/leadbot && venv/bin/python main.py inbox
```

## Templates

`templates/<industry>.txt` is used when a lead's `industry` matches (e.g. `sacco`, `school`). Otherwise `default.txt`. The subject is the template's own fixed `Subject:` line. Only industries marked `approved: true` in `uses.yaml` are emailed; leads in other industries are skipped and stay waiting. With `USE_AI_OPENER=false` in `.env` (the default) emails are templates only: no opener, and `{uses}` is the first three uses for the industry in `uses.yaml`. With `true`, the body has two AI slots: `{opener}` (one sentence, at most 20 words, saying what the lead does in our own words; left out when there is no good one, so the email starts with "I'm Florence from TalkSasa Communications in Nairobi.") and `{uses}` (picked from that industry's approved list in `uses.yaml`, never invented). Other placeholders: `{company} {sender} {our_company} {phone} {website} {profile_line} {attachment_line}` (`{profile_line}` is "Company profile: <PROFILE_URL>", or nothing if `PROFILE_URL` is empty).

### A/B/C rotation (sacco, school, church, fintech, digital_lender, hr_payroll, saas, tech_startup, ecommerce, delivery_app, edtech, healthtech, microfinance, payment_provider, payg_energy, software_agency, software_vendor)

These niches have three first emails, one per technique: `templates/<niche>_A.txt` (quick question), `_B.txt` (free test) and `_C.txt` (niche angle), each with its own follow-up 1 in `templates/followup/<niche>_<variant>.txt`, and one follow-up 2 for all of them, `templates/followup2/<niche>.txt`. A lead gets the variant sent least so far in its niche (random on a tie) when its first email goes out, and keeps it for its follow-ups; it is saved on the lead and on every sent row (`template_variant`). `variants: [A, B]` in `uses.yaml` switches a variant off for new leads. These first emails carry no PDF: `{profile_line}` links to the profile instead.

Every one of them asks for a 15-minute meeting: `{slot1}` and `{slot2}` are two times from `MEETING_TIMES` on different working days (no weekends or Kenyan public holidays, see `rotation.py`), 2 to 7 working days after the email goes out, picked per lead, e.g. "Tuesday 4 Nov at 10am". `{booking_line}` is "Or pick any time that suits you here: <BOOKING_URL>", or nothing without `BOOKING_URL`. `{meet_options}` offers a visit first to SACCOs, schools and churches, and a video call first to the rest. `{free_sms}`, `{setup_days}` and `{price_from}` are `OFFER_FREE_SMS`, `SETUP_TIME` and `PRICE_FROM`: nothing is sent while any of those three is empty.

Leads emailed before the rotation keep their old wording: `templates/<niche>.txt` and `templates/followup/<niche>.txt` stay as the legacy templates. Their follow-up 1 gets the meeting request added before the signature, and their follow-up 2 is the niche's new one. The old follow-up 2s are kept in `templates/legacy/followup2/` and no longer sent.

### Who the email goes to, and the opener

Before a lead's first email, the prepare job reads its website (`contacts.py`; no manual step): the homepage, the team, about, leadership and contact pages it, the other pages and the sitemap link to, the usual addresses of those, and PDFs on the site's own domain (a company profile or brochure first), at most 15 per site. Free sources only, and an address is never guessed or built from a name. Everyone with one of these titles is kept in `lead_contacts`, best first: Founder/CEO/Managing Director, then CTO/Head of Technology, then Product Manager/Head of Product, then Operations/Commercial Lead; then the general inboxes sales@, partnerships@, business@, hello@, contact@, info@. Each person gets a confidence: **high** when their address is published on the company's own site on their own card (same block as their name and title); **medium** when an address on the company's own domain plainly is theirs (jane.wanjiru@, jwanjiru@) and is found elsewhere on the site, in a company PDF or in the site's JSON-LD Person data; **low** when their name and title are there but no address of theirs is (kept, never emailed). The first email goes to the highest-ranked person with high or medium confidence, and `{greeting}` is "Hello Jane,"; otherwise to the best general inbox, otherwise to the address the lead already had (kept in `source_email` when it changes), with "Hello,". Leads already emailed never change address. The CRM lead page lists every contact found with title, address, confidence and the page or PDF it came from; `python main.py contacts [--recent N]` shows how many leads got a named contact, by title and confidence.

**Leads from an imported list** (a CBK directory, a CSV): the list's address isn't trusted. Before the first email the lender's own website is read and an address it publishes today is used: a named person only at high confidence, otherwise the best inbox in `ROLE_ORDER` (then any other inbox it publishes, never a person's own address), and only if its mail server answers. If the site publishes none, the list's address is kept only if it is on the site's own domain and its mail server answers; otherwise the lead is excluded as "no current address" and never emailed. A site that won't load is tried at 3 checks before the list's address is judged on its own, and a DNS lookup that times out is tried again: neither excludes a lead. The prepare job does this for each lead before its first email; `python main.py list-addresses [--limit N]` does it now for all of them and prints how many changed, were kept, skipped or are waiting.

With `USE_AI_OPENER=true`, `WRITER_MODEL` writes `{opener}`: one sentence (at most 25 words) about one specific fact on the lead's own site, saved with the exact sentence it comes from and that page's address. It is used only if it passes a check in code (that sentence is on that page; the opener adds no number or name the page doesn't have) and a second check by the AI (`GROQ_MODEL`). If anything fails, the email is the normal template without an opener, and the lead page in the CRM says why. The A/B/C first emails have `{opener}` as the first line after the greeting. The CRM lead page shows the contact, the opener and its source; What's working compares emails with and without an opener, and to a named contact against a role address.

## Getting leads (companies.csv)

Microfinance banks: `python targeting.py import-microfinance` adds every bank in the Central Bank of Kenya's latest directory of licensed microfinance banks (found on centralbank.go.ke/bank-supervision) as a `microfinance` lead, skipping any already there. `python targeting.py import-lenders` does the same for CBK's directory of digital credit providers. `python targeting.py import-payment-providers` adds every entry in CBK's latest directories of authorised payment service providers and licensed money remittance providers as `payment_provider` leads (a company in both is added once).

Columns: `company,website,industry,email`. Leave `email` blank to have it scraped. Good public sources: SASRA licensed SACCO list, Ministry of Education school lists, Kenya Yellow Pages, chamber of commerce and trade association member lists. Skip LinkedIn and Google Maps scraping (against their terms).

## Proposals from the CRM

**New proposal** (CRM, admin and sales) writes two things: a **proposal** (a document, attached as a PDF on TalkSasa letterhead with the logo and contact details) and a short **email** to go with it. Fill in the recipient's email (a known lead fills in the company, website, industry and contact), the company, its **industry** (pick from the list or type your own), **where you are with them** (new prospect; we've spoken; already has an SMS provider; has a provider and we've spoken; they asked for a proposal; follow-up on a proposal we sent), what the company does and needs, and what's happened so far (this wins over the scenario). **Draft proposal and email** writes both; **Redraft the proposal** or **Redraft the email** rewrites one without touching the other, and **Download PDF** gives the PDF as it will be attached. Unsent work is kept in the browser.

- **Where the words come from.** Everything about TalkSasa (who we are, Isuzu, Sun King and Centipid as clients, services, the three price tiers, sender ID fees, getting started, contact details) is taken word for word from `company_facts.yaml`, the only source of facts and prices; reseller prices are never quoted. `WRITER_MODEL` writes only the parts about them: a short section on who they communicate with, the 3-4 SMS uses that fit them with one example message, which services to propose, and the middle of the email. What it's told about each industry (who they text, the uses to choose from, what to avoid; insurers and brokers, for example, never get medical details) is in `proposal_industries.yaml`; what each scenario's email must do, its subject, whether it introduces TalkSasa and whether the PDF is attached, in `proposal_scenarios.yaml`. Both can be edited without touching the code.
- **Every email** is written whole by `WRITER_MODEL` (greeting to "Kind regards,"), including its one next step, in the closing style each scenario sets in `proposal_scenarios.yaml` with the two call times: a direct ask for a short call (new prospect, spoken, requested), a soft one or an offer to keep in touch (has a provider), or asking whether they've had a chance to look (follow-up). Someone who doesn't know us gets TalkSasa introduced once, in the AI's own words, inside a sentence. The same AI call edits its draft so it reads as one person's note, then the checks run. Only a serious problem (a made-up figure, no next step, criticising their provider) gets one more pass, kept if it fixes it; anything else is shown to the sender. "I hope you're doing well" openers are taken out and the attachment is "the attached proposal", never "PDF".
- **The sales voice.** Every proposal email, follow-ups included, is written as an experienced B2B salesperson in a genuine business conversation: why we're writing to this organisation, the SMS uses that fit their industry and what those messages do for them (timely notices, fewer missed messages, delivery reports), what the proposal covers, and a direct ask for a brief call at the two times offered. Never hesitant ("I think", "I believe"), never pushy or excited, no promised revenue, savings or retention, no discounts or "negotiable" unless the notes or history say they raised price ("the proposal sets out the applicable pricing"; the proposal itself doesn't say prices are negotiable either), and someone with a provider is offered TalkSasa as an alternative or second route, never told to switch. The scenario examples in `proposal_scenarios.yaml` follow the same standard; speed words ("instantly") are taken out.
- **Checks.** Every number not in `company_facts.yaml` is highlighted in both texts, and the email is checked for length (100-160 words; 60-120 for a follow-up), run-on sentences, our notes or standard description pasted in, made-up timing, the call times offered, marketing words ("seamless", "innovative", "instant"...), introducing TalkSasa to people who know us, criticising their current provider, a missing next step and an attachment it doesn't mention. Sounding unsure, bringing up negotiating or discounts, assuming they want to switch or resell, promising results, offering a time we didn't give, or being so generic it could go to any business (no use specific to them) counts as serious and gets the one fix-up pass. What's left is shown for the sender to fix.
- **Their website.** When the form has a website (or the lead does), the homepage and about page are fetched at once with the scraper (10 seconds per page; whatever has arrived after 10 seconds is used). The AI gets their own words about what they do, at most 150: the homepage's description and the sentences that say what they do, without menus, dates, contacts, calls to action, staff biographies or text aimed at an AI. It may mention one specific thing from it in the email's opening and the proposal's need, and only what the site says. A site that can't be read doesn't stop the draft: the page says "website couldn't be read".
- **Drafting runs in the background.** Draft proposal and email starts a job on the server and the page checks on it every 2 seconds ("Writing the proposal…", "Writing the email…", "Polishing…"), filling the proposal box as soon as it's ready; a failure shows why, with a Retry button. Jobs are kept in the web process's memory for 10 minutes (`start.py` runs one web process). `POST /api/crm/proposals/draft?wait=true` answers with the draft itself, for scripts.
- **Groq's free tier.** Proposals use `GROQ_PROPOSAL_KEY` if set (a second free key, so drafting never uses up what reply labels and openers need), otherwise `GROQ_API_KEY`. gpt-oss models are asked for short reasoning and capped at 2,500 tokens for the proposal and 800 for an email, and the prompts carry only what applies to this draft. A rate-limited model is waited for once, as long as Groq's Retry-After says (at most 20 seconds); then `PROPOSAL_FALLBACK_MODEL`'s models are tried in order (default `openai/gpt-oss-20b,llama-3.3-70b-versatile`, each with its own limits), and the draft says "Written with the backup model". It fails only when every model does. `python main.py ai-usage` shows where the day's tokens went.
- **Follow-up** goes as a reply in the same thread as the last proposal to that address (subject "Re: ...", In-Reply-To and References set, the earlier email quoted), without the PDF unless "Attach the proposal again" is ticked.
- The company profile PDF can be attached as well (unticked by default). Nothing goes out until someone presses **Send**.

- **Who it's from.** If the sender's CRM email is in `CRM_MAILBOXES`, from their own mailbox, signed with their name, phone and email. Otherwise from `CRM_FROM_EMAIL` as "{name} from TalkSasa", with Reply-To their own email. Both use `SMTP_HOST`/`SMTP_PORT` (and `IMAP_HOST` to read and file in Sent). Every proposal is Cc'd to `CRM_CC_EMAIL`; the proposal PDF goes with it, and the company profile PDF (the one set in Email templates, else `ATTACH_PDF`) too when ticked.
- **What it records.** The proposal (text, type, sender, time, status "proposal sent") on the lead, which is made if neither its address nor its domain is known and linked if one is. The lead is assigned to the sender and moves to "Proposal sent" (one that has replied, has a meeting or is won or lost keeps its stage), its history says so, and its email domain goes on the do-not-contact list, so the bot's own templates and follow-ups stop for that company (never for a free-mail domain like gmail.com: then only that lead stops). Proposals aren't counted toward `DAILY_LIMIT` or `GROUP_DAILY_LIMIT`.
- **Replies to proposals.** Each inbox check also signs in to each mailbox in `CRM_MAILBOXES` and asks the server only for mail from the addresses and company domains of leads that person sent a proposal or CRM email to. It is labelled, linked to the lead, shown in the CRM and alerted on Telegram as usual, and left unread in their mailbox; no other mail is read, stored or shown. If a mailbox can't be signed in to, admins see a warning in the CRM and Telegram gets one alert a day naming the mailbox (never the password).
- **Copies.** Every email sent from the CRM (replies and new emails) is Cc'd to `CRM_CC_EMAIL`. Each genuine reply to the bot's own emails (not a bounce, auto-reply, out-of-office, helpdesk acknowledgement or unsubscribe) is forwarded once to `CRM_CC_EMAIL` from the bot's mailbox, with the reply attached and a note giving its label, company, niche and its CRM link (`CRM_URL`). The bot's own cold emails and follow-ups never get a Cc.
- `CRM_DRY_RUN=true` records proposals, CRM emails and forwards but sends none of them.

`CRM_MAILBOXES` holds passwords: it is read from the environment only (put it in `.env` on the server, never in a file that is committed), and is never logged, shown, saved to the database or written to a file.

## Before the first real send

- [ ] Separate outreach domain (not talksasa.co.ke), so spam flags can't hurt the main domain
- [ ] SPF, DKIM and DMARC records set on that domain (check at mail-tester.com, aim for 9/10+)
- [ ] Send a few test emails to your own Gmail and check they land in Inbox, not Spam
- [ ] Start at `DAILY_LIMIT=20–25`, raise by ~10/day each week if bounces stay under 3%
- [ ] Confirm with your boss whether TalkSasa needs ODPC registration for this

## What each label does

| Label | Lead status | Alert you? |
|---|---|---|
| interested | replied | 🔥 yes |
| question | replied | ❓ yes |
| needs_review | replied | no (stays unread in inbox) |
| not_interested | replied | no (stays unread in inbox) |
| out_of_office | replied | no |
| unsubscribe | unsubscribed, never emailed again | no |
| bounce (hard: no such user, domain not found, or not known) | bounced; that address is never emailed again | no |
| bounce (soft: mailbox full, try later) | unchanged; the lead isn't tried again for 24 hours | no |

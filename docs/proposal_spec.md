# FEATURE ENHANCEMENT: INTELLIGENT PROPOSAL WRITING MODULE – TALKSASA LEADBOT

## 1. PROJECT CONTEXT

I want to improve the existing Proposal Writing functionality in my TalkSasa LeadBot.

Most of the proposal-writing functionality has already been implemented. The remaining important part is making the generated proposals and accompanying emails sound natural, professional, relevant to each business and appropriate to the sales situation.

This is NOT a request to build an entirely new proposal-writing system.

First, inspect the existing codebase and understand:
- How the current proposal-writing feature works.
- How company information is entered and stored.
- How AI is currently used to generate proposals.
- How generated proposals and emails are displayed.
- How editing, saving, downloading and sending currently work.
- Which AI provider and existing integrations are being used.

Preserve existing working functionality. Extend and improve the current implementation rather than unnecessarily rebuilding it.

Do not introduce paid APIs, paid AI services or new subscriptions. Reuse the project's existing AI configuration and free/local tools.

## 2. PRIMARY OBJECTIVE

Build an intelligent proposal-writing workflow that allows me to:

1. Enter information about a prospective company.
2. Provide details about what the company does and its industry.
3. Specify the relationship or communication history with the prospect.
4. Generate a personalised TalkSasa bulk SMS proposal.
5. Generate a suitable introductory or follow-up email to accompany the proposal.
6. Review and edit both documents before sending.
7. Save or export the final proposal and email.

The AI must understand the prospect's business and identify realistic opportunities where TalkSasa's bulk SMS services could be useful.

The generated content should not sound like generic AI-generated marketing material.

## 3. TALKSASA COMPANY KNOWLEDGE BASE

The AI must have a consistent understanding of TalkSasa Communications Ltd.

Company description:

TalkSasa Communications Ltd is a Kenyan bulk SMS service provider helping businesses and organisations communicate with their customers and stakeholders through SMS.

Our services include:

- Bulk SMS messaging.
- Transaction notifications.
- OTP and authentication messages.
- Payment and account reminders.
- Customer notifications and announcements.
- Custom sender IDs.
- SMS API integration.
- Delivery reports.
- Free API integration support.

Our platform supports organisations that need to communicate with customers, subscribers, members, employees or other stakeholders.

TalkSasa serves different business sectors, including ISPs, fintech companies, smart metering companies, water companies and SaaS businesses.

Important positioning rules:

- Introduce TalkSasa as a bulk SMS provider.
- Do not describe TalkSasa primarily as a cloud services company.
- Do not exaggerate our capabilities.
- Do not claim to have features that have not been confirmed.
- Do not invent client names, partnerships, testimonials or statistics.
- Do not make unsupported claims about delivery speeds, uptime or superiority over competitors.
- Do not overwhelm prospects with a long list of services.
- Explain only the services relevant to the particular prospect.

The objective is to communicate what TalkSasa does clearly and confidently.

## 4. COMPANY INFORMATION INPUT

The existing company-information input should be retained and improved where necessary.

The user should be able to provide:

- Company name.
- Company website (optional).
- Industry or business niche.
- Company description.
- Products or services offered.
- Relevant information about its operations.
- Contact person's name (optional).
- Any known communication requirements.
- Additional notes from research or previous conversations.

The user should be able to enter information in ordinary language rather than being forced to complete complicated forms.

Allow the user to provide additional context in a free-text field.

The AI must use the information supplied instead of inventing details.

If company information is insufficient, generate a sensible draft using only available information rather than fabricating facts.

## 5. INDUSTRY-SPECIFIC PERSONALISATION

This is one of the most important aspects of the feature.

The AI should understand that different industries use bulk SMS differently.

It should identify relevant communication opportunities based on the company's actual operations.

Below are examples of how the system should reason.

### A. INTERNET SERVICE PROVIDERS (ISPs)

Possible SMS applications:

- Internet subscription renewal reminders.
- Payment confirmations.
- Service interruption notifications.
- Planned maintenance announcements.
- Customer account notifications.
- Subscription expiry reminders.
- Promotional packages and offers.

Position TalkSasa as a solution that can support subscriber communication and customer notifications.

### B. SCHOOLS AND EDUCATIONAL INSTITUTIONS

Possible SMS applications:

- Fee payment reminders.
- Fee balance notifications.
- Payment confirmations.
- Parent-teacher meeting announcements.
- Academic calendar updates.
- Examination timetable notifications.
- Emergency announcements.
- School event reminders.
- General communication with parents and guardians.

Explain how SMS can provide schools with a direct way to reach parents, guardians, students and staff.

Do not assume the school has a particular school management system.

### C. SACCOs AND FINANCIAL INSTITUTIONS

Possible SMS applications:

- Deposit notifications.
- Withdrawal notifications.
- Loan disbursement alerts.
- Loan repayment reminders.
- Loan balance notifications.
- Member account updates.
- Meeting announcements.
- OTP and authentication messages.

Focus on timely member communication and transaction notifications.

### D. FINTECH AND DIGITAL FINANCIAL SERVICES

Possible SMS applications:

- OTP and authentication messages.
- Transaction alerts.
- Payment confirmations.
- Loan application updates.
- Loan disbursement notifications.
- Repayment reminders.
- Account activity notifications.

Emphasise the role of SMS in customer notifications and transaction communication.

Do not make claims about financial security or regulatory compliance that have not been verified.

### E. WATER COMPANIES AND SMART METERING BUSINESSES

Possible SMS applications:

- Water bill notifications.
- Payment confirmations.
- Outstanding balance reminders.
- Meter reading updates.
- Service interruption announcements.
- Consumption notifications.
- Customer account updates.

Focus on keeping customers informed about their accounts, payments and services.

### F. LOGISTICS AND COURIER COMPANIES

Possible SMS applications:

- Shipment notifications.
- Delivery status updates.
- Dispatch notifications.
- Delivery confirmation messages.
- Pickup reminders.
- Customer notifications.
- OTP verification for collection, where applicable.

Focus on timely communication throughout the delivery process.

### G. HEALTHCARE FACILITIES AND CLINICS

Possible SMS applications:

- Appointment reminders.
- Appointment confirmations.
- Follow-up reminders.
- Payment notifications.
- General announcements.
- Service updates.

Respect patient privacy. Do not include sensitive medical information in proposed message examples.

### H. HOTELS AND HOSPITALITY

Possible SMS applications:

- Booking confirmations.
- Reservation reminders.
- Check-in notifications.
- Customer updates.
- Promotional announcements.
- Event notifications.

### I. RETAIL AND E-COMMERCE

Possible SMS applications:

- Order confirmations.
- Payment notifications.
- Delivery updates.
- Promotional campaigns.
- Customer loyalty notifications.
- Special offer announcements.

### J. CHURCHES AND RELIGIOUS ORGANISATIONS

Possible SMS applications:

- Service announcements.
- Event reminders.
- Meeting notifications.
- Member communication.
- Fundraising or contribution reminders.
- Important organisational updates.

### K. REAL ESTATE AND PROPERTY MANAGEMENT

Possible SMS applications:

- Rent reminders.
- Payment confirmations.
- Maintenance notifications.
- Tenant announcements.
- Property updates.
- Meeting reminders.

### L. GENERAL BUSINESS AND SAAS COMPANIES

Possible SMS applications:

- User verification.
- OTP messages.
- Transaction notifications.
- Subscription reminders.
- Account updates.
- Product announcements.
- Customer engagement campaigns.

IMPORTANT:

These are examples, not mandatory content.

The AI must select only the most relevant applications for the specific business.

It should not insert every possible use case into a proposal.

A proposal for a school should not read like a proposal for an ISP.

## 6. PROPOSAL DOCUMENT GENERATION

The proposal should be a professional business document, not simply an email with a heading.

Suggested structure:

1. Proposal title.
2. Prepared for.
3. Prepared by TalkSasa Communications Ltd.
4. Introduction to TalkSasa.
5. Understanding the prospect's business and communication needs.
6. Relevant bulk SMS applications.
7. Proposed TalkSasa services.
8. Implementation approach, where relevant.
9. Pricing, using verified rates only.
10. Conclusion and suggested next steps.
11. TalkSasa contact information.

The AI should adapt the structure depending on the prospect.

For example:
- A school proposal should focus on parents, students, fee reminders and school announcements.
- An ISP proposal should focus on subscribers, renewals, payments and service notifications.
- A fintech proposal should focus on OTPs, transaction alerts and customer notifications.

Avoid unnecessary sections.

### Proposal writing standards

- Use professional business English.
- Keep paragraphs relatively short.
- Use meaningful headings.
- Avoid excessive bullet points.
- Do not repeat the same information.
- Avoid exaggerated marketing language.
- Do not make unsupported claims about the prospect.
- Make the document specific to the company.
- Keep the proposal informative without making it unnecessarily lengthy.

The document should be ready for human review and professional presentation.

### Pricing rules

Never invent SMS rates, sender ID registration fees or other charges.

Use existing verified pricing information from the application or information explicitly provided by the user.

If pricing is unavailable:
- Leave a clearly editable placeholder.
- Or omit the pricing section where appropriate.

Never present an assumed price as an official TalkSasa rate.

## 7. EMAIL GENERATION – EQUALLY IMPORTANT

The email accompanying the proposal must be treated as a separate piece of writing.

It should introduce TalkSasa naturally, establish relevance and encourage the recipient to review the attached proposal.

The email should not reproduce the entire proposal.

The email should generally be around 80–150 words, depending on the scenario.

### STANDARD TALK Sasa INTRODUCTION

Use this as the underlying company introduction:

"TalkSasa Communications Ltd is a Kenyan bulk SMS provider helping businesses communicate with their customers through reliable and efficient SMS services."

The AI may adapt this wording slightly to fit the email, but should preserve its meaning.

The introduction should not become a lengthy company profile.

### EMAIL WRITING STYLE

The emails must sound like they were written by a real salesperson.

Use:
- Natural professional language.
- Straightforward sentences.
- Clear introductions.
- Relevant company observations.
- Polite, non-pushy calls to action.

Avoid AI-sounding phrases such as:

- "I hope this email finds you well."
- "In today's fast-paced digital landscape."
- "We are thrilled to introduce."
- "Revolutionise your business communication."
- "Unlock your business potential."
- "Leverage cutting-edge technology."
- "Seamless communication solutions."
- "We are excited to embark on this journey."

Do not overuse words such as innovative, transformative, robust, comprehensive and cutting-edge.

Avoid overly enthusiastic sales language.

Do not make the prospect feel that we are desperate for their business.

## 8. DIFFERENT SALES AND COMMUNICATION SCENARIOS

The system must support the following scenarios.

The user should be able to specify the scenario before generating the proposal and email.

### SCENARIO 1: NEW PROSPECT – FIRST CONTACT

Situation:

We have identified a company and want to introduce TalkSasa and its services.

Email objective:

- Introduce TalkSasa.
- Briefly explain what we do.
- Demonstrate that we understand the company's business.
- Identify one or two relevant SMS applications.
- Introduce the attached proposal.
- Invite the recipient to review it or discuss further.

The email should not assume the prospect has a communication problem.

Example:

Subject: Bulk SMS Proposal – TalkSasa Communications

Hello [Name],

I hope you're doing well.

I'm reaching out from TalkSasa Communications, a Kenyan bulk SMS provider helping businesses communicate with their customers through SMS.

Having looked at [Company Name] and its operations, I believe our services could be relevant to your customer communication, particularly for [relevant use case].

I've attached a proposal outlining our services and how they could support your communication needs.

I'd appreciate an opportunity to hear your thoughts and explore whether there's a good fit.

Kind regards,
[Name]
TalkSasa Communications Ltd

### SCENARIO 2: PREVIOUS CONVERSATION – SHARING A PROPOSAL

Situation:

We have already spoken to someone at the company.

They may already understand who TalkSasa is and what we offer.

We simply want to share the proposal as discussed.

Email objective:

- Acknowledge the previous conversation.
- Naturally introduce the attached proposal.
- Briefly state what the document covers.
- Invite feedback or questions.

Do not reintroduce TalkSasa at length.

Example:

Subject: TalkSasa Bulk SMS Proposal

Hello [Name],

It was a pleasure speaking with you.

As discussed, I'm sharing our TalkSasa bulk SMS proposal for your review. It provides an overview of our services, possible applications and pricing.

Please have a look when convenient. I'd be happy to clarify anything or discuss any areas where you may need further information.

Looking forward to your feedback.

Kind regards,
[Name]
TalkSasa Communications Ltd

### SCENARIO 3: PROSPECT ALREADY HAS AN SMS PROVIDER

Situation:

The prospect has informed us that they already have an existing bulk SMS provider.

We want to introduce TalkSasa as an alternative.

Email objective:

- Respectfully acknowledge their existing provider.
- Avoid criticising their current arrangement.
- Introduce TalkSasa as another option.
- Briefly highlight relevant services.
- Share the proposal for consideration.
- Keep the door open for future business.

Positioning:

TalkSasa can be considered as:
- An alternative provider.
- An option for future requirements.
- An additional provider where relevant.
- An option for comparing services and pricing.

Do not immediately push them to switch.

Example:

Subject: TalkSasa Bulk SMS Services – Proposal for Consideration

Hello [Name],

Thank you for getting back to us.

I understand that you already have a bulk SMS provider in place. I'd still appreciate the opportunity to introduce TalkSasa Communications as an alternative you could consider.

We provide bulk SMS services for business communication, including customer notifications, OTPs, transaction alerts and reminders. Our platform also supports API integration, custom sender IDs and delivery reports, with free integration support.

I've attached our proposal for your consideration. It would be great to have TalkSasa considered should you wish to explore another provider or review your available options.

Kind regards,
[Name]
TalkSasa Communications Ltd

### SCENARIO 4: PROSPECT ALREADY HAS A PROVIDER AND WE HAVE SPOKEN TO THEM

Situation:

We have already spoken to the prospect and established that they use another SMS provider.

They have agreed to receive our proposal.

Email objective:

- Refer to the previous discussion.
- Acknowledge their current provider without making it the focus.
- Share the proposal.
- Position TalkSasa as an alternative for consideration.

Example:

Subject: TalkSasa Bulk SMS Proposal

Hello [Name],

Thank you for taking the time to speak with me.

As discussed, I understand you already have an SMS provider. I'm sharing our proposal to give you an overview of TalkSasa's services and pricing for consideration.

We'd appreciate being considered as an alternative should you need to explore other options in the future.

Please feel free to reach out if you have any questions.

Kind regards,
[Name]
TalkSasa Communications Ltd

### SCENARIO 5: PROSPECT REQUESTED A PROPOSAL

Situation:

The prospect has explicitly requested that we send a proposal.

Email objective:

- Acknowledge their request.
- Share the requested document.
- Briefly explain its contents.
- Invite questions or clarification.

Do not spend unnecessary space introducing TalkSasa again if the prospect already knows us.

### SCENARIO 6: FOLLOW-UP AFTER SHARING A PROPOSAL

Situation:

We previously sent a proposal but have not received feedback.

Email objective:

- Refer to the previously shared proposal.
- Politely ask whether they have had an opportunity to review it.
- Offer clarification.
- Encourage a response without sounding pushy.

Avoid making the recipient feel pressured.

Example:

Subject: Follow-up on TalkSasa Bulk SMS Proposal

Hello [Name],

I wanted to follow up on the bulk SMS proposal we shared earlier and check whether you've had an opportunity to review it.

I'd be happy to clarify any details or discuss any questions you may have.

Looking forward to hearing your thoughts.

Kind regards,
[Name]
TalkSasa Communications Ltd

## 9. USER INTERFACE AND WORKFLOW

Integrate these capabilities into the existing proposal-writing interface.

The user should be able to:

1. Enter or paste company information.
2. Select or enter the company's industry.
3. Select the sales scenario.
4. Add additional notes about previous conversations.
5. Generate the proposal.
6. Generate the accompanying email.
7. Review both outputs.
8. Edit the proposal and email independently.
9. Regenerate either output without losing the other.
10. Save and export the final documents.

Suggested scenario choices:

- New prospect / first contact.
- Previous conversation.
- Already has an SMS provider.
- Already has a provider and we've spoken.
- Prospect requested a proposal.
- Follow-up on an existing proposal.

Allow additional context to override assumptions made by the selected scenario.

For example, if the user selects "Already has an SMS provider" and indicates that the prospect has agreed to receive a proposal, the AI should understand that this is a proposal-sharing opportunity rather than a cold introduction.

Do not force the user to enter information that is already available in the lead record.

## 10. AI GENERATION LOGIC

The AI should follow this sequence:

STEP 1: UNDERSTAND THE COMPANY

Identify:
- Industry.
- What the company does.
- Its customers or stakeholders.
- Relevant communication activities.

STEP 2: IDENTIFY SMS OPPORTUNITIES

Select the most relevant SMS applications.

Do not assume every company needs every TalkSasa service.

STEP 3: UNDERSTAND THE SALES CONTEXT

Identify the selected relationship scenario.

Consider previous conversations, existing providers and the prospect's stated requirements.

STEP 4: GENERATE THE PROPOSAL

Create a business-specific document using verified TalkSasa information.

STEP 5: GENERATE THE EMAIL

Generate a separate email matching the sales context.

STEP 6: VALIDATE THE OUTPUT

Check:
- Are company details accurate?
- Are proposed use cases relevant?
- Is the TalkSasa introduction accurate?
- Is the tone natural?
- Does the email match the relationship scenario?
- Are there unsupported claims?
- Is pricing verified?
- Is the email concise?
- Does the email refer naturally to the attached proposal?

If any details are missing, use placeholders or omit them rather than inventing information.

## 11. QUALITY CONTROL – IMPORTANT

The feature must avoid generic AI-generated proposals.

For example:

BAD:
"TalkSasa is delighted to present a revolutionary bulk SMS solution that will transform your institution's communication landscape."

BETTER:
"TalkSasa provides bulk SMS services that can help your institution communicate important updates, fee reminders and announcements to parents and students."

BAD:
"We understand that your current SMS provider may not be meeting your expectations."

BETTER:
"I understand that you already have an SMS provider in place. We'd appreciate the opportunity to introduce TalkSasa as an alternative you could consider."

BAD:
"Our innovative platform guarantees seamless communication and unmatched delivery."

BETTER:
"Our platform supports bulk SMS messaging, delivery reports and API integration."

The objective is to sound credible, clear and human.

## 12. TECHNICAL IMPLEMENTATION REQUIREMENTS

Before modifying anything:

- Inspect the existing implementation.
- Identify reusable components, prompts and services.
- Understand the existing data structures.
- Avoid duplicating functionality.
- Maintain existing database compatibility.
- Reuse the current AI provider and configuration.
- Do not introduce paid services.
- Do not break existing lead management, email or proposal functionality.

Implement the scenario selection and industry-aware generation using maintainable, reusable code.

Keep TalkSasa's company information and writing guidelines centralised so they can be updated without rewriting every scenario prompt.

Where possible, separate:
- Company knowledge.
- Industry-specific guidance.
- Scenario-specific guidance.
- Proposal generation.
- Email generation.
- Output validation.

Ensure the generated email and proposal remain editable.

Preserve the existing human approval process. The AI must never automatically send a generated proposal or email without explicit user approval.

## 13. ACCEPTANCE CRITERIA

The feature will be considered complete when:

1. I can enter details about a school and generate a school-specific proposal.
2. I can enter details about an ISP and generate an ISP-specific proposal.
3. Different industries receive genuinely different and relevant proposals.
4. I can choose whether a prospect is new, previously contacted or already has a provider.
5. Each scenario produces an appropriately worded email.
6. Emails do not repeatedly introduce TalkSasa to people who already know us.
7. Existing-provider prospects are approached respectfully.
8. The generated content does not sound robotic or overly promotional.
9. No unsupported company claims or invented pricing appear.
10. I can edit the email independently of the proposal.
11. Existing proposal-writing functionality continues working.
12. The complete workflow uses the existing free/local-compatible infrastructure.

FINAL INSTRUCTION:

Do not just add more generic templates.

I want an intelligent proposal-writing assistant that understands the company, its industry, the relevance of TalkSasa's services and the relationship we have with the prospect.

The generated proposal should make the prospect feel that we understand their business.

The email should feel like a real person from TalkSasa took time to write it.

Keep it simple, professional, relevant and commercially sensible.

First audit the existing implementation, then propose the smallest effective set of changes and implement them without disrupting working functionality.
## 14. ADDITIONS FROM FLORENCE (these override anything above that conflicts)

1. Single knowledge base: use the existing company_facts.yaml as the only source of TalkSasa facts and prices. Do not create a second one. Put the industry guidance (section 5) and scenario guidance (section 8) in their own editable files next to it.
2. Client names: Isuzu, Sun King and Centipid are confirmed clients and may be named as proof (they are in company_facts.yaml). No other client names.
3. Pricing: use only the tiers in company_facts.yaml (KES 0.35 / 0.30 / 0.25 by top-up size) and always say prices are negotiable. Never quote reseller prices.
4. Every email ends with one clear, polite next step: a short call (two suggested times, or "tell me a day that suits you better") or asking for the best number to reach them. Soft, never pushy, but never without a next step.
5. Do not use "I hope you're doing well" or "I hope this email finds you well" in any email, including the examples above.
6. The proposal document is exported as a PDF on TalkSasa letterhead and attached to the email automatically. It goes out through the existing proposal sending: from the salesperson's own mailbox, Cc CRM_CC_EMAIL, only after a person clicks Send.
7. Scenario 6 (follow-up) is sent as a reply in the same email thread as the original proposal, without attaching the proposal again unless the user ticks a box.
8. Keep everything already built: sending as the salesperson, Cc, reply tracking, do-not-contact for the bot, CRM records, CRM_DRY_RUN.

---
title: Interview guide
status: living
owner: Shahbaz, Waqar
version: 1.0.0
last_updated: 2026-12-27
applies_to: v1.0.0-rc.1
---

# Interview guide

Three conversations of 30 minutes with people who could use a firewall for model updates, or who would have to
trust one. The aim is to find out **what they would need**, not to sell the project.

State: the guide is ready. **No interview has taken place.** Nothing in this project may be called "what users said"
before the notes exist.

## Why

We built the firewall from papers and from our own threat model. We do not know whether

- the evidence we show (recall, false alarms, intervals) is what convinces somebody to rely on it;
- a wrongly stopped participant or a missed attacker is worse for them;
- a stake that can be lost is a reason to join or a reason to stay away.

Each answer can change a requirement. That is the test for a good question: if no answer would change anything, leave
it out.

## Whom to ask

| # | Who | Why this person | Where to look |
|---|---|---|---|
| 1 | Somebody from a lab that works on federated learning or language models | knows the attacks and will find the gaps in our evaluation | own department, a co-author of a paper in [RELATED_WORK](RELATED_WORK.md), a university in the city |
| 2 | Somebody from the data team of a bank or a hospital | has data that may not leave the house, and rules to follow | alumni, internship contacts |
| 3 | An engineer who runs models and uses adapters made by others | decides today whether a downloaded adapter is used | a software company, a local meetup |

Not friends from the project, and not the supervisor: they want us to do well. If only two people say yes, do two, and
write that it were two.

## Before

1. Ask the supervisor whether the department wants an ethics form for interviews. **Do this first.**
2. Send the note below at least two days before. No answer means no.
3. Print the questions. One of us asks, the other writes. Do not record sound unless they agreed to it in the form.

### Note to the participant (send this)

> We are two final-year students of Bahria University Islamabad. Our project checks the updates that people send when they
> train a language model together, and leaves out the ones that look poisoned. We would like to know what somebody in
> your work would need before relying on such a check.
>
> **What it involves:** a talk of about 30 minutes, in person or online. We take written notes.
>
> **It is voluntary.** You can leave out any question and stop at any time, without a reason. Until **[date]** you can also ask
> us to delete your notes; after that the report is printed.
>
> **What we do with it:** we write a summary for our project report. Your name, your employer and anything that would point to you
> are left out. We describe you only as, for example, "an engineer at a software company". In a small field a careful reader may
> still guess, so please do not tell us anything confidential about your employer.
>
> **Quotes:** if we want to quote a sentence, we send it to you first and use it only if you say yes.
>
> **Keeping:** the notes stay on our two computers, without your name, and are deleted after the project has been graded.
>
> Contact: **[your names and university addresses]**. Supervisor: **[name]**.

### Consent (ask before the first question; tick with them)

| | Yes | No |
|---|---|---|
| I have read the note and could ask questions about it | ☐ | ☐ |
| I take part of my own free will, and I know that I can stop at any time | ☐ | ☐ |
| I agree that written notes are taken | ☐ | ☐ |
| I agree that the sound is recorded and deleted once it is written down *(only if you want to record)* | ☐ | ☐ |
| A summary without my name and employer may be used in the project report | ☐ | ☐ |
| You may ask me later whether you can quote a sentence | ☐ | ☐ |
| My employer may be named *(normally: No)* | ☐ | ☐ |

Date, first name or initials: ______

The wording follows the [consent guidance of the UK Data Service](https://ukdataservice.ac.uk/app/uploads/consentformguidance.pdf).
It says itself that no form fits every study, so adapt it to what your department asks for.

## The talk

Start with their work, show the project late. Whoever has seen a demo first talks about the demo.

| Minutes | Part |
|---|---|
| 0 to 3 | Thank them, go through the consent, ask what they do in a normal week |
| 3 to 12 | **Today** (questions 1 to 4) |
| 12 to 22 | **What they would need** (5 to 9) |
| 22 to 27 | Show one quarantined client in the console (Clients, open one), then questions 10 and 11 |
| 27 to 30 | "What did we forget to ask?" Thank them. Ask about quotes |

### Questions

**Today**

1. When did you last use a model, an adapter or a data set that somebody else had made? What did you check before you used it?
2. Tell me about a time when something from outside turned out to be bad. How did you notice?
3. Could your organisation train a model together with others? What would stop it?
4. What do you do today against an update or an adapter that was poisoned on purpose? *("Nothing" is a good answer. Write it down.)*

**What you would need**

5. Suppose a program says "leave this participant's update out". What would you want to see before you believe it?
6. Which mistake is worse for you: an honest participant is stopped, or an attacker gets through? How often would each still be acceptable?
7. What failure would make you switch it off for good?
8. Where would it have to run, and what may it not do? *(own servers, no internet, who may see the updates, which rules apply)*
9. Who in your organisation would have to say yes?

**After they have seen a verdict**

10. What do you understand from this page? What is missing? *(Do not explain. Write down what they misread.)*
11. In our design participants put down a deposit, and a proven repeat attacker loses it. What do you think of that? What if it hits somebody
    honest?

**How to ask.** One question at a time. Then be quiet. "Can you give me an example?" is the best second question. Do
not defend the project; if they are wrong about it, that is a finding about our explanation.

## After: one page per talk

Write it the same day, from the notes. Copy this:

```markdown
# Interview N

- Date, length, in person or online:
- Role (general words only):
- Consent: taken part yes/no, summary yes/no, may be asked about quotes yes/no

## What they do today
-

## What would convince them
-

## What would be unacceptable
-

## Constraints where they work
-

## About the deposit and false slashes
-

## What they misread in the console
-

## Surprises
-

## Sentences worth quoting (exact words; ask before use)
-
```

Do not put these pages into the repository: they describe a person, and everybody with access would see them. Keep them on
your two computers.
Write **no** name in them; keep the list of names on paper.

## Then: what changes

When at least two pages exist, write one page `INTERVIEW_FINDINGS.md` in this folder:

| Finding | Said by how many | Requirement it touches | Change, or why not |
|---|---|---|---|

- At most two quotes, each only after the person has agreed to that sentence.
- Count people, not percentages. Three people are three opinions.
- A finding against the project goes in like any other.

## Changelog

- 1.0.0 (2026-12-27): first version (P7-04). No interview has taken place yet.

# Prompt: clear messages and a run that keeps going

Paste the block below into Claude Code, in a repository where agent-kit is installed.
It changes two things: the messages become plain and have one fixed shape, and the run
solves what it can by itself and stops only when a person is really needed.

Written 2026-11-30. Not yet applied to the kit in this repository.

```text
I want to change how agent-kit talks to me and how it behaves when it gets stuck.
Read .claude/skills/run-book/SKILL.md, kb-tools/flow.py and the agent files first.
Do not edit yet. Step 1 below comes first.

PROBLEM 1: I do not understand the messages I get.
They describe the machinery ("flow stopped at T2.3, phase tests_review, verdict CHANGES").
I need to know what it means for me.

Every time the run stops, or I ask "where are we", answer in this fixed shape, nothing else:

  Where we are: <ticket and subtask by title, not only by id; how many are done out of how many>
  What happened: <one or two sentences, the cause in plain words>
  What I need from you: <the exact question with options a, b, c and the one you recommend, or "nothing">
  What happens next: <one sentence>

Rules for the wording:
- Plain English for a strong reader who is not a native speaker. Short sentences.
- No internal words (phase names, state fields, guard names, verdict codes) unless you
  explain them in a few words.
- Between stops, no narration. One line for each finished subtask is enough.
- If you have several questions, ask them all in one message, numbered.

Example of a good message:
  Where we are: pull request 2 of 4 (Cart totals), piece 3 of 4.
  What happened: the tests for the discount rule were rejected twice in review, because they
  do not cover a quantity of zero. I set this piece aside and continued with the next one.
  What I need from you: nothing right now.
  What happens next: I finish piece 4, then come back to this one with the advisor's answer.

PROBLEM 2: the run stops too often. I want it to keep going like a loop.

Solve it yourself and continue, without asking me:
- a failing test, a lint error, a change outside the allowed files, an agent that returns FAIL,
  a tool error, a small unclear detail that is cheap to change later.
- Order: retry inside the existing limits, then ask the advisor agent (the higher model) with
  the facts, apply its answer, continue.
- If one subtask still cannot finish, set it aside with a plain question for me and go on with
  the next subtask that does not depend on it. One stuck subtask must not stop the whole run.

Stop and ask me only when:
- the design document or the knowledge base is contradictory or silent on something that matters,
- the work needs a change of scope, a public interface or a data schema that the plan does not name,
- an action cannot be undone,
- a permission is missing that only I can give,
- everything that is left depends on something that is set aside.

Limits that stay as they are: the retry and advisor limits, all guards, and never push.
"Keep going" means move to the next piece of work, not retry without end.

HOW TO DO IT
1. Show me a short list of the files you will change, and three sample messages in the new
   shape: a pull request is finished, a subtask is set aside, a question for me. Wait for my yes.
2. Prefer to make flow.py print the plain message itself, so the wording costs no model tokens
   and is the same every time. The skill then only passes it on.
3. After the change, show me the real output of `python3 kb-tools/flow.py status`.
4. Put a copy of every changed file in agent-work/kit-patch/ with a short README, like last time.
```

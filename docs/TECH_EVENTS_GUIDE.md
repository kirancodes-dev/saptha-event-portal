# Running tech events in SapthaEvent

This guide is for the SPOC and coordinators who run a tech event, and for the students who take part. It covers hackathons, coding contests, quizzes, paper presentations, ideathons, design challenges, project expos, robotics, CTFs and tech workshops.

## 1. Which tools each kind of event gets

Create the event as usual in the event wizard and pick its type. The type decides which tools appear:

| Type | Tools |
|---|---|
| Hackathon | Submission page, online test, challenge board |
| Coding contest | Online test, challenge board, score import |
| Quiz | Online test (prelims), stage scoring (finals) |
| Paper presentation, ideathon / pitch, design challenge, project expo | Submission page |
| Robotics competition | Stage scoring (runs and rounds) |
| Capture the flag (CTF) | Challenge board |
| Workshop, club activity | Online test (pre or post test) |
| Custom event | Every tool, when its category is Technical |

All scores end up in the event's leaderboard, next to any judges' scores, and the "send the top N through" buttons use the same rounds as the rest of the app.

## 2. For the SPOC: where to start

1. Open **SPOC dashboard → your event**.
2. Click **Tech tools: online test, challenges, stage scoring**. This is the tools page (`/tech/<event id>/tools`). It shows one card per tool, with its state (not set up, open, closed) and the links to share.
3. For a paper presentation, ideathon, design challenge or project expo, use **Submissions: problems, form, deadline** on the same dashboard.

The public list of all tech events is at **`/tech`**. Anyone can open it without logging in.

## 3. Online test (quiz prelims, coding screening, workshop tests)

**Set up**
1. Tools page → **Online test → Manage**.
2. Fill **Title**, **Instructions**, **Opens**, **Closes** (in the event's own time zone) and **Duration (minutes, 1–300)**. Choose **Marks off per wrong answer**, **Shuffle the question order for each team**, and whether to show right and wrong answers after submitting. Press **Save settings**.
3. Add questions one at a time with **Add a question**, or paste many at once. In the paste box, leave a blank line between questions and mark the right option with `*`:

   ```
   What does HTML stand for?
   A) High Text Machine Language
   *B) HyperText Markup Language
   C) Hyper Tool Multi Language
   Points: 2
   Explanation: HTML is the markup language of the web.
   ```

   Any block that can't be read is listed with the reason, so you can fix it.
4. Press **Publish**. The app refuses if there are no questions or the times are missing.

**On the day**
- Each registered team takes the test once. The lead or any member can start it; a member who opens it later continues the same attempt.
- Answers save as they are picked. When the time runs out, the test submits itself.
- The answers are never sent to the browser before the team submits.

**After**
- **Use these marks as scores** puts the marks into the leaderboard.
- **Send top N through** moves the best N teams to the next round and marks the rest out. Ties at the cut-off all go through.
- **Results CSV** downloads every attempt.

## 4. Challenge board (coding contests, CTFs, hackathon side quests)

**Set up**
1. Tools page → **Challenge board → Manage**.
2. Set **Opens**, **Closes**, **Tries per team per minute**, and optionally **Freeze the public scoreboard at**. Tick **Public scoreboard** if anyone should see the scores without logging in. **Save settings**.
3. **Add challenge**: Title, Category, Points, Description, Hint (optional) and the **Flag or answer**. The answer is stored only in scrambled form, so nobody can read it back. Tick **Release it now**, or release it later with **Release**.

**On the day**
- Teams open the board from their dashboard (**Challenges**), type an answer and press **Submit**. A wrong answer says only "not correct".
- The public scoreboard is at `/tech/<event id>/scoreboard`. Put it on a projector. After the freeze time the public board stops changing; the SPOC still sees the real order.

**After**
- **Use as scores** puts the points into the leaderboard. **Send the top N teams through** works as for the test. **Scoreboard CSV** downloads it.

## 5. Stage scoring (quiz finals, robo races, live rounds)

1. Tools page → **Stage scoring**.
2. Pick the finalists (at least two registered teams), the point buttons (for example +10, +5, −5), the rounds (one per line) and an optional board heading.
3. During the final, press a team's button to add or take away points. **Custom points** takes any number. **Undo** removes the last entry only. **Switch** moves to the next round.
4. The live board is at `/tech/<event id>/stage/board`. It refreshes by itself and shows team names only.
5. When it's over, press **Finish**, then **Use as scores** to send the totals to the leaderboard. **Reopen** lets you correct a mistake.

An assigned coordinator can run the console. Other coordinators and students can't.

## 6. Importing scores from an outside platform

For a coding round run on HackerRank, Codeforces, Unstop or similar:

1. Download the results from that platform.
2. On the tools page, paste one line per team into **Import**: an email (the lead's or any member's) or the team name, then the score. Commas, tabs and semicolons all work, and a header line is skipped:

   ```
   email,score
   asha@snpsu.edu.in,450
   Team Rocket,390
   ```

3. Press **Import and use as scores**. Lines the app couldn't match are listed. Importing again replaces the earlier import only. Judges' scores stay as they are.

## 7. Paper presentations, ideathons, design challenges, project expos

These use the same submission page as hackathons:

1. SPOC dashboard → **Submissions: problems, form, deadline**.
2. Add the problem statements or themes, build the submission form (abstract, PDF or link fields), and set the opening time and deadline. Extend the deadline there if needed.
3. Team leads see **Submission page** on their dashboard. The page is titled for the event's type, for example "Paper presentation".
4. Judges score the submissions as usual, and the leaderboard ranks them.

## 8. For students

1. Register for the event as usual. Find all tech events at `/tech`.
2. On **My dashboard**, your registration shows buttons for whatever is open: **Submission page** (team lead), **Online test** (once published) and **Challenges** (once released).
3. Online test: start it inside the window, pick answers (they save as you go) and press **Submit the test** before the timer ends.
4. Challenges: type the answer and press **Submit**. Watch the limit on tries per minute.
5. Results and round status appear on your dashboard as they do for other events.

## 9. Things to know

- Times are entered and shown in the event's own time zone.
- Every tool checks that the person is registered (or is staff) for that event.
- Nothing on the tools page sends emails by itself.

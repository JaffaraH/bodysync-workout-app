# BodySync privacy policy

*Last updated: 12 December 2026.*

BodySync is a free, personal fitness tracker. This page says what information it uses, where that information goes, and how to remove it.

**The short version.** Your workouts are saved in a private, hidden folder in your own Google Drive. The people who run BodySync have no database and cannot read them. Nothing is sold, shared or used for ads.

## What BodySync gets from Google

When you choose "Continue with Google", BodySync asks Google for four permissions:

| Permission | What it is for |
|---|---|
| Sign you in (OpenID) | To know that you are you. |
| Your email address | Shown as "Signed in as ...", and to tell accounts apart inside the app. |
| Your name and profile | Your first name, used to greet you. |
| Access to BodySync's own app-data folder in your Google Drive | To save and load your workouts. This is a hidden folder that only BodySync can open. It does **not** let BodySync see, list or change any of your other Drive files or folders. |

## What is stored, and where

- **What:** your workouts, lifts, playlists, skills, weekly plan, settings, the meals you save, and any exercises you create (including their photos). It is kept as one small file named `bodysync.json`.
- **Where:** in the hidden app-data folder of **your** Google Drive. It does not appear among your Drive files and cannot be shared. You can read it only by signing in to BodySync.
- **Not on our side:** the BodySync server keeps no copy. Your name and email are not written to any database or file by BodySync. Your Google access token is held only in your browser's sign-in cookie and in the running page session, and it is not saved by BodySync.
- **Hosting:** the app runs on Streamlit Community Cloud, which handles your requests while you use the app (as any web host does) but is not given a copy of your workouts to keep.
- **On your own computer** (the version with no sign-in), everything stays in a file on that computer.

## How the Google data is used and shared

- Used only to provide the features you see: signing you in, showing your name, and saving and loading your workouts.
- **Not** sold, **not** shared with anyone, **not** used for advertising, and **not** used to build profiles, to train AI or machine-learning models, or for anything unrelated to BodySync's own features.
- No human at BodySync reads your data. Our use of information received from Google APIs follows the [Google API Services User Data Policy](https://developers.google.com/terms/api-services-user-data-policy), including its Limited Use requirements.

## Optional features that send text elsewhere

Only if you use them:

- **FitBuddy, weekly plans and meal ideas (AI).** What you type, and a photo if you add one, is sent to Google's Gemini service to get an answer. Plan and meal requests also include the short profile you saved in BodySync: age, weight, height, fitness level and any health conditions you wrote down. Your name, your email address and your workout history are not sent. On Gemini's free tier, Google may use what is sent to improve its products, so leave out anything you want kept private (you can leave the health-conditions box empty). If you paste your own Gemini key, it stays in your browser session and is not saved. BodySync does not use any Google account data to train AI models.
- **Fun GIFs, if turned on.** Your browser loads GIF images from GIPHY.
- **Recipe search, if the app owner turned it on.** Your search text is sent to Edamam.

## How long it is kept, and how to delete it

- Your data stays in your Drive until you remove it. BodySync never deletes it behind your back and keeps nothing after you leave.
- **Delete everything:** in Google Drive go to Settings > Manage apps > BodySync > Delete hidden app data.
- **Stop BodySync's access:** open [myaccount.google.com/permissions](https://myaccount.google.com/permissions), choose BodySync, and remove access. The app will then ask you to sign in again.
- Inside the app, signing out ends the session in that browser.

## Protection

Everything between your browser, BodySync and Google travels over encrypted connections (HTTPS). Sign-in is handled by Google, so BodySync never sees or stores your Google password.

## Children

BodySync is not aimed at children under 13.

## Changes

If this policy changes, the date at the top changes. The latest version is always the one in the BodySync code repository.

## Contact

Questions or deletion requests: open an issue at <https://github.com/JaffaraH/bodysync-workout-app/issues>.

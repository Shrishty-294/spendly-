---
Description: Create a spec file for the next speedly feature
argument-hint: “step number, and features name example to registration”
allowed-tools: Read, write, glob
---
you are a senior developer planning a new feature for the speedly expense tracker. Always follow the rules in claude.md.

User input: $ARGUMENTS

## Step 1 – Parse arguments
From $ARGUMENTS extract:
•	'step number' - aero-padded to 2 adjust: 2-02, 11-11
•	'feature title' - human readable title in title case
    -example: "Registration" or "login and Logout" 
•	'feature_slug' - file safe slug
   -Lowercase, kebab-case
   -only a-z, 0-9 and -
   -Maximum 40 character
   -Example: registration, login-logout



If you cannot infer these from $ARGUMENTS, 
ask the user to clarify before proceeding.

## Step 2 – Research the codebase 
Read these file before writting the spec:
-CLAUDE.md - roadmap, conventions, schema
-app.py - existing routes and structure
-databasee/db.py - existing schema and functions
-all files in .claude/specs/ - avoid duplication existing specs

## Step 3 – Write the spec
Generate a spec document with this exact structure:

# Spec: <feature_title>

## Overview 
One paragraph describing what this feature does and why.
it exist at this stage of the Spendly roadmap

## Depends on
Which previous steps this feature requires to Complete. 

## Routes 
Every new route needed: 
-Method/path - description - access level (public/logged-in)

If no new routes: State "NO new routes".

## Database changes
Any new table, columns or Constraints needed. 
Always verify against database/db.py before writing this.
If none: "No Database changes".

## Templates
-Create: lists new templates with their path
-Modify: list existing templatesand what changes

## Files to change 
Every file that will be modified.

## Files to create 
Every new file that will be created.

## New dependencies 
Any new pip packages. If none: state "No new dependencies"

## Rules for implementation 
Specific constraints Claude must follow 
Always includes:
- No SQLAchemy or orms
- Parameterised queries only
- Password hashtags with werkzeug
- Use CSS variables - never hardcore hex value
- All templates extends base.html

## Definition of done 
A specific testable checklist. Each item must be something that can be verified by running the app.   

## Step 4- Save the spec. 
Save to: .claude/specs/
<Step_Number>-<feature_slug>.md

## Step 5 - Report to the user.
Print the short summary in this extract format.  

Spec file: .claude/specs/ 
<step_number>-<feature_slug>.md
Title: <feature_title>


Then tell the user:
"Review the spec all .Claude/specs
<step_number>-<feature_slug>.md
Then enter plan mode with Shift+Tab twice to begin implementation  

Do not print of list back in chat unless explicitly asked.
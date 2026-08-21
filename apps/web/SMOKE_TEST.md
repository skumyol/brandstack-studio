# Frontend Smoke Test Checklist

Run `./run_dev.sh` then manually verify each item below.

## 1. Landing & Auth

- [ ] `http://localhost:4567` loads landing page with login/register links
- [ ] Register page creates account and redirects to projects
- [ ] Login page authenticates and redirects to projects
- [ ] Logout returns to landing

## 2. Settings

- [ ] Settings page loads at `/settings`
- [ ] Can add an OpenAI API key
- [ ] Can delete an API key

## 3. Projects Dashboard

- [ ] `/projects` lists existing projects
- [ ] Create new project form works
- [ ] Clicking a project opens workspace

## 4. Project Workspace

- [ ] Workflow sidebar shows all steps with correct statuses
- [ ] Brief editor loads existing brief content
- [ ] Brief editor saves changes
- [ ] Chat panel loads message history on page reload
- [ ] Provider/model/agent selectors work
- [ ] Sending a chat message streams a response (use mock provider)
- [ ] "Save as Output" creates an output in the library

## 5. Output Library

- [ ] Outputs appear as cards with title, type, version
- [ ] Status dropdown changes output status (draft → reviewed → approved)
- [ ] Critique button generates critique text
- [ ] Critique scores display as colored badges (Strong=green, Medium=amber, Weak=red)
- [ ] Markdown export downloads `.md` file
- [ ] Deck JSON export downloads `.json` file
- [ ] InDesign export downloads `.idjs` file

## 6. Workflow Progression

- [ ] Marking a step as completed advances the next step to active
- [ ] Skipping a step unblocks the next step
